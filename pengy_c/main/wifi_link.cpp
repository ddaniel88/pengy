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
std::atomic<uint32_t> s_disconnects{0};
esp_timer_handle_t s_retry_timer = nullptr;
int s_backoff_s = 1;

void retry_cb(void*)
{
    esp_wifi_connect();
}

void schedule_retry()
{
    if (esp_timer_is_active(s_retry_timer)) {
        return;
    }
    esp_timer_start_once(s_retry_timer, static_cast<uint64_t>(s_backoff_s) * 1000000ULL);
    s_backoff_s = s_backoff_s * 2 > kMaxBackoffS ? kMaxBackoffS : s_backoff_s * 2;
}

void on_event(void*, esp_event_base_t base, int32_t id, void* data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_connected.exchange(false)) {
            ++s_disconnects;
            const auto* d = static_cast<wifi_event_sta_disconnected_t*>(data);
            ESP_LOGW(TAG, "disconnected, reason %d", d ? d->reason : -1);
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

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);  // same as the MicroPython version: no power saving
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
