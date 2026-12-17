#include "mqtt_link.h"

#include <atomic>
#include <cstdio>
#include <cstring>

#include "clock.h"
#include "esp_crt_bundle.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "mqtt_client.h"

namespace {

const char* TAG = "mqtt";
constexpr int kAckRing = 16;

esp_mqtt_client_handle_t s_client = nullptr;
QueueHandle_t s_commands = nullptr;
std::string s_prefix;     // "<base>/<uid>/"
std::string s_cmd_topic;  // "<base>/<uid>/cmd/#"
std::string s_cmd_prefix; // "<base>/<uid>/cmd"
std::string s_status_topic;
std::string s_uri;
std::string s_client_id;
MqttSettings s_settings;

std::atomic<bool> s_connected{false};
std::atomic<uint32_t> s_last_ack_s{0};
std::atomic<uint32_t> s_disconnects{0};
std::atomic<uint32_t> s_dropped{0};
// Since boot: enqueued = acked + expired + still waiting in the outbox.
std::atomic<uint32_t> s_enqueued{0};
std::atomic<uint32_t> s_acked_total{0};
std::atomic<uint32_t> s_expired{0};
std::atomic<int> s_acked[kAckRing];
std::atomic<int> s_acked_pos{0};

void remember_ack(int msg_id)
{
    ++s_acked_total;
    const int pos = s_acked_pos.fetch_add(1) % kAckRing;
    s_acked[pos] = msg_id;
    s_last_ack_s = uptime_s();
}

void handle_data(const esp_mqtt_event_handle_t e)
{
    // A command must arrive in one piece, must not be retained (an old command
    // must not be executed on every connect) and must be on the cmd topic.
    if (e->retain) {
        ESP_LOGW(TAG, "ignoring retained command");
        return;
    }
    if (e->current_data_offset != 0 || e->data_len != e->total_data_len) {
        return;
    }
    if (e->topic_len < static_cast<int>(s_cmd_prefix.size()) ||
        std::strncmp(e->topic, s_cmd_prefix.c_str(), s_cmd_prefix.size()) != 0) {
        return;
    }
    CommandMsg msg;
    if (e->data_len <= 0 || e->data_len >= static_cast<int>(sizeof msg.json)) {
        ESP_LOGW(TAG, "command too large (%d bytes)", e->data_len);
        return;
    }
    std::memcpy(msg.json, e->data, e->data_len);
    msg.json[e->data_len] = '\0';
    if (xQueueSend(s_commands, &msg, 0) != pdTRUE) {
        ESP_LOGW(TAG, "command queue full");
    }
}

void on_event(void*, esp_event_base_t, int32_t id, void* data)
{
    const auto e = static_cast<esp_mqtt_event_handle_t>(data);
    switch (static_cast<esp_mqtt_event_id_t>(id)) {
    case MQTT_EVENT_CONNECTED:
        ESP_LOGI(TAG, "connected");
        s_connected = true;
        if (esp_mqtt_client_enqueue(s_client, s_status_topic.c_str(), "online", 0, 1, 1, true) >= 0) {
            ++s_enqueued;
        }
        esp_mqtt_client_subscribe(s_client, s_cmd_topic.c_str(), 1);
        break;
    case MQTT_EVENT_DISCONNECTED:
        if (s_connected.exchange(false)) {
            ++s_disconnects;
            ESP_LOGW(TAG, "disconnected");
        }
        break;
    case MQTT_EVENT_PUBLISHED:
        remember_ack(e->msg_id);
        break;
    case MQTT_EVENT_DELETED:
        // Not acknowledged within OUTBOX_EXPIRED_TIMEOUT_MS (30 s): esp-mqtt gave up on it
        // (needs CONFIG_MQTT_REPORT_DELETED_MESSAGES).
        ++s_expired;
        ESP_LOGW(TAG, "message %d expired unacknowledged", e->msg_id);
        break;
    case MQTT_EVENT_DATA:
        handle_data(e);
        break;
    case MQTT_EVENT_ERROR:
        if (e->error_handle != nullptr) {
            ESP_LOGW(TAG, "error type=%d tls=0x%x sock_errno=%d", static_cast<int>(e->error_handle->error_type),
                     static_cast<unsigned>(e->error_handle->esp_tls_last_esp_err),
                     e->error_handle->esp_transport_sock_errno);
        }
        break;
    default:
        break;
    }
}

}  // namespace

void mqtt_start(const MqttSettings& s, QueueHandle_t command_queue)
{
    if (s_client != nullptr) {
        return;
    }
    s_settings = s;
    s_commands = command_queue;
    for (auto& a : s_acked) {
        a = -1;
    }

    s_prefix = s.base_topic + "/" + s.uid + "/";
    s_cmd_prefix = s_prefix + "cmd";
    s_cmd_topic = s_cmd_prefix + "/#";
    s_status_topic = s_prefix + "status";
    s_uri = std::string(s.tls ? "mqtts://" : "mqtt://") + s.host + ":" + std::to_string(s.port);

    // Same client id as the MicroPython version: "pengy_" + MAC
    uint8_t mac[6] = {};
    esp_efuse_mac_get_default(mac);
    char id[32];
    std::snprintf(id, sizeof id, "pengy_%02x%02x%02x%02x%02x%02x", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    s_client_id = id;

    esp_mqtt_client_config_t cfg = {};
    cfg.broker.address.uri = s_uri.c_str();
    if (s.tls) {
        cfg.broker.verification.crt_bundle_attach = esp_crt_bundle_attach;
    }
    cfg.credentials.client_id = s_client_id.c_str();
    if (!s_settings.user.empty()) {
        cfg.credentials.username = s_settings.user.c_str();
    }
    if (!s_settings.password.empty()) {
        cfg.credentials.authentication.password = s_settings.password.c_str();
    }
    cfg.session.keepalive = s.keepalive_s;
    cfg.session.last_will.topic = s_status_topic.c_str();
    cfg.session.last_will.msg = "offline";
    cfg.session.last_will.qos = 1;
    cfg.session.last_will.retain = 1;
    cfg.network.reconnect_timeout_ms = 15000;
    cfg.network.timeout_ms = 10000;
    cfg.outbox.limit = 16 * 1024;  // messages awaiting acknowledgement; anything beyond is dropped

    s_client = esp_mqtt_client_init(&cfg);
    if (s_client == nullptr) {
        ESP_LOGE(TAG, "client init failed");
        return;
    }
    esp_mqtt_client_register_event(s_client, MQTT_EVENT_ANY, on_event, nullptr);
    esp_mqtt_client_start(s_client);
    ESP_LOGI(TAG, "started: %s client_id=%s", s_uri.c_str(), s_client_id.c_str());
}

bool mqtt_started()
{
    return s_client != nullptr;
}

bool mqtt_connected()
{
    return s_connected;
}

int mqtt_publish(const char* suffix, const char* payload, bool retain)
{
    if (s_client == nullptr || !s_connected) {
        ++s_dropped;
        return -1;
    }
    const std::string topic = s_prefix + suffix;
    const int id = esp_mqtt_client_enqueue(s_client, topic.c_str(), payload, 0, 1, retain ? 1 : 0, true);
    if (id < 0) {
        ++s_dropped;
    } else {
        ++s_enqueued;
    }
    return id;
}

bool mqtt_acked(int msg_id)
{
    if (msg_id <= 0) {
        return false;
    }
    for (const auto& a : s_acked) {
        if (a == msg_id) {
            return true;
        }
    }
    return false;
}

uint32_t mqtt_seconds_since_ack()
{
    return uptime_s() - s_last_ack_s;
}

uint32_t mqtt_disconnects()
{
    return s_disconnects;
}

uint32_t mqtt_dropped()
{
    return s_dropped;
}

uint32_t mqtt_enqueued_count()
{
    return s_enqueued;
}

uint32_t mqtt_acked_count()
{
    return s_acked_total;
}

uint32_t mqtt_expired_count()
{
    return s_expired;
}
