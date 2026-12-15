#include "wifi_link.h"

#include <atomic>
#include <cstring>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"

namespace {

const char* TAG = "wifi";
constexpr int kMaxBackoffS = 60;

std::atomic<bool> s_connected{false};
std::atomic<bool> s_restarting{false};  // interface is being switched off and on
std::atomic<uint32_t> s_disconnects{0};
std::atomic<uint32_t> s_failed{0};
std::atomic<uint32_t> s_iface_restarts{0};
std::atomic<int> s_last_reason{0};
std::atomic<uint32_t> s_last_activity_s{0};
esp_timer_handle_t s_retry_timer = nullptr;
std::atomic<int> s_backoff_s{1};

uint32_t now_s()
{
    return static_cast<uint32_t>(esp_timer_get_time() / 1000000);
}

void schedule_retry()
{
    if (esp_timer_is_active(s_retry_timer)) {
        return;
    }
    const int b = s_backoff_s;
    esp_timer_start_once(s_retry_timer, static_cast<uint64_t>(b) * 1000000ULL);
    s_backoff_s = b * 2 > kMaxBackoffS ? kMaxBackoffS : b * 2;
}

// One connect attempt. If the driver refuses it, no DISCONNECTED event will
// follow, so the next attempt is scheduled here; otherwise it would be lost.
void try_connect()
{
    if (s_connected || s_restarting) {
        return;  // esp_wifi_connect() on a live link would drop it
    }
    s_last_activity_s = now_s();
    const esp_err_t err = esp_wifi_connect();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "connect refused: %s", esp_err_to_name(err));
        schedule_retry();
    }
}

void retry_cb(void*)
{
    try_connect();
}

void on_event(void*, esp_event_base_t base, int32_t id, void* data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        s_restarting = false;
        try_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_restarting) {
            return;  // caused by our own esp_wifi_stop()
        }
        const auto* d = static_cast<wifi_event_sta_disconnected_t*>(data);
        const int reason = d ? d->reason : -1;
        s_last_reason = reason;
        s_last_activity_s = now_s();
        ++s_failed;
        if (s_connected.exchange(false)) {
            ++s_disconnects;
            ESP_LOGW(TAG, "disconnected, reason %d", reason);
        } else {
            ESP_LOGW(TAG, "connect failed, reason %d", reason);
        }
        schedule_retry();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const auto* e = static_cast<ip_event_got_ip_t*>(data);
        ESP_LOGI(TAG, "connected, ip " IPSTR, IP2STR(&e->ip_info.ip));
        s_backoff_s = 1;
        s_connected = true;
    }
}

}  // namespace

void wifi_start(const char* ssid, const char* password, const char* hostname)
{
    esp_netif_t* netif = esp_netif_create_default_wifi_sta();
    esp_netif_set_hostname(netif, hostname);

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));

    esp_timer_create_args_t targs = {};
    targs.callback = retry_cb;
    targs.name = "wifi_retry";
    ESP_ERROR_CHECK(esp_timer_create(&targs, &s_retry_timer));

    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, nullptr));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, nullptr));

    wifi_config_t wc = {};
    std::strncpy(reinterpret_cast<char*>(wc.sta.ssid), ssid, sizeof(wc.sta.ssid) - 1);
    std::strncpy(reinterpret_cast<char*>(wc.sta.password), password, sizeof(wc.sta.password) - 1);
    wc.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;          // strongest AP with the same name
    wc.sta.sort_method = WIFI_CONNECT_AP_BY_SIGNAL;

    s_last_activity_s = now_s();
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);  // same as the MicroPython version: no power saving
}

void wifi_kick()
{
    ESP_LOGW(TAG, "no connect attempt for a while, starting one");
    try_connect();
}

void wifi_restart_interface()
{
    ESP_LOGW(TAG, "%u failed attempts, switching Wi-Fi off and on",
             static_cast<unsigned>(s_failed.load()));
    s_restarting = true;
    esp_timer_stop(s_retry_timer);
    s_connected = false;
    s_last_activity_s = now_s();
    ++s_iface_restarts;
    esp_wifi_stop();
    // STA_START clears s_restarting and starts the first attempt. The retry pause
    // is kept, so a dead access point does not cause a restart every minute.
    if (esp_wifi_start() != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_start failed");
        s_restarting = false;
        schedule_retry();
        return;
    }
    esp_wifi_set_ps(WIFI_PS_NONE);
}

bool wifi_connected()
{
    return s_connected;
}

int wifi_rssi()
{
    if (!s_connected) {
        return 0;
    }
    wifi_ap_record_t ap = {};
    if (esp_wifi_sta_get_ap_info(&ap) != ESP_OK) {
        return 0;
    }
    return ap.rssi;
}

uint32_t wifi_disconnects()
{
    return s_disconnects;
}

uint32_t wifi_failed_attempts()
{
    return s_failed;
}

uint32_t wifi_interface_restarts()
{
    return s_iface_restarts;
}

int wifi_last_reason()
{
    return s_last_reason;
}

uint32_t wifi_last_activity_s()
{
    return s_last_activity_s;
}
