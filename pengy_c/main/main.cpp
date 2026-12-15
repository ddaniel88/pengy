// Pengy - main program.
//
// Tasks:
//   main      this loop: sends minute/agg/diag, SC window, commands, health, LED
//   sampler   reads sensors every 3 s, sends a Record at each minute boundary (sampler.cpp)
//   sc        HTTP upload to Sensor.Community (sensor_community.cpp)
//   ota       only while an update is in progress (ota_update.cpp)
//   esp-mqtt  broker connection, keepalive, reconnecting (ESP-IDF)
//
// SPS30 diagnostics ("sps30_diag"): the command is checked here (seq in NVS), the probe
// runs in the sampler task, the report is sent here on diag (max. 3 attempts, 30 s apart).
//
// Recovery rules: no confirmed MQTT message for N minutes -> restart.
// Wi-Fi does not come back -> new attempt / interface off-on / restart after 10 min
// (logic/wifi_watchdog.h). Deliberate restarts are reported as restart_by in the boot diag.
// Stall of any monitored task -> task watchdog -> core dump -> restart.

#include <string>

#include "app_config.h"
#include "cJSON.h"
#include "board.h"
#include "clock.h"
#include "commands.h"
#include "diag.h"
#include "esp_app_desc.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "led.h"
#include "logic/aqi.h"
#include "logic/average_window.h"
#include "logic/wifi_watchdog.h"
#include "mqtt_link.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "ota_update.h"
#include "payloads.h"
#include "sampler.h"
#include "sensor_community.h"
#include "wifi_link.h"

namespace {

const char* TAG = "main";
constexpr uint32_t kOtaMaxSeconds = 15 * 60;
constexpr uint32_t kBootDiagWaitForClockS = 90;
constexpr uint32_t kBootDiagRetryS = 30;
constexpr uint32_t kSps30ReportRetryS = 30;
constexpr int kSps30ReportAttempts = 3;
const char* kSps30Nvs = "pengy_sps30";

// sps30_diag seq must be strictly greater than the last accepted one. It is stored in NVS
// BEFORE the action is queued, so a command is never repeated after a restart.
// A damaged/unavailable NVS refuses the command (fail closed), as in MicroPython.
bool sps30_seq_accept(int32_t seq)
{
    nvs_handle_t h;
    if (nvs_open(kSps30Nvs, NVS_READWRITE, &h) != ESP_OK) {
        return false;
    }
    int32_t last = 0;
    const esp_err_t err = nvs_get_i32(h, "seq", &last);
    bool ok = err == ESP_OK || err == ESP_ERR_NVS_NOT_FOUND;
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        last = 0;
    }
    ok = ok && seq > last && nvs_set_i32(h, "seq", seq) == ESP_OK && nvs_commit(h) == ESP_OK;
    nvs_close(h);
    return ok;
}

class App {
public:
    App(const AppConfig& cfg, QueueHandle_t minutes, QueueHandle_t commands)
        : cfg_(cfg), minutes_(minutes), commands_(commands)
    {
        sc_last_ = diag_last_ = uptime_s();
    }

    [[noreturn]] void run()
    {
        for (;;) {
            esp_task_wdt_reset();
            const uint32_t now = uptime_s();

            start_mqtt_when_ready(now);

            Record minute;
            if (xQueueReceive(minutes_, &minute, pdMS_TO_TICKS(200)) == pdTRUE) {
                on_minute(minute);
            }

            send_sc_if_due(now);
            send_boot_diag(now);
            send_periodic_diag(now);
            handle_commands(now);
            send_sps30_report(now);
            ota_trial_tick(boot_delivered_, now);
            check_wifi(now);
            check_health(now);
            update_led();
        }
    }

private:
    void start_mqtt_when_ready(uint32_t now)
    {
        // A pause after boot reduces the current surge (Wi-Fi + TLS right at startup).
        if (mqtt_started() || now < static_cast<uint32_t>(cfg_.boot_quiet_s) || !wifi_connected()) {
            return;
        }
        MqttSettings s;
        s.host = cfg_.mqtt_host;
        s.port = cfg_.mqtt_port;
        s.tls = cfg_.mqtt_tls;
        s.user = cfg_.mqtt_user;
        s.password = cfg_.mqtt_password;
        s.base_topic = cfg_.base_topic;
        s.uid = cfg_.uid;
        s.keepalive_s = cfg_.mqtt_keepalive_s;
        mqtt_start(s, commands_);
    }

    void on_minute(const Record& r)
    {
        led_set_aqi(aqi_level(r));

        const std::string payload = payload_minute(cfg_.uid, r);
        if (!payload.empty()) {
            mqtt_publish("minute", payload.c_str(), cfg_.mqtt_retain);
        }
        ESP_LOGI(TAG, "minute ts=%lld samples=%d pm2_5=%.2f pm_rejected=%d", static_cast<long long>(r.ts),
                 r.count, r.has_field(Field::Pm25) ? r.get(Field::Pm25) : -1.0, r.pm_rejected ? 1 : 0);

        // 10-minute aggregate aligned to the hour (:00, :10, ...)
        const int64_t window = static_cast<int64_t>(cfg_.agg_minutes) * 60;
        const int64_t start = r.ts - (r.ts % window);
        if (agg_start_ >= 0 && start != agg_start_) {
            publish_agg();  // missed end of window
        }
        agg_start_ = start;
        agg_.add(r);
        if ((r.ts + 60) % window == 0) {
            publish_agg();  // last minute of the window
        }

        if (cfg_.sc_enabled) {
            sc_.add(r);
        }
    }

    void publish_agg()
    {
        if (!agg_.empty()) {
            Record a = agg_.result();
            a.ts = agg_start_ + static_cast<int64_t>(cfg_.agg_minutes) * 60;
            const std::string payload = payload_agg(cfg_.uid, a, cfg_.agg_minutes);
            if (!payload.empty()) {
                mqtt_publish("agg", payload.c_str(), cfg_.mqtt_retain);
            }
        }
        agg_.reset();
        agg_start_ = -1;
    }

    void send_sc_if_due(uint32_t now)
    {
        if (!cfg_.sc_enabled || now - sc_last_ < static_cast<uint32_t>(cfg_.sc_interval_s)) {
            return;
        }
        sc_last_ = now;
        if (sc_.empty()) {
            return;
        }
        sc_submit(sc_.result());
        sc_.reset();
    }

    void send_boot_diag(uint32_t now)
    {
        if (boot_delivered_) {
            return;
        }
        if (boot_msg_id_ > 0 && mqtt_acked(boot_msg_id_)) {
            boot_delivered_ = true;
            diag_boot_delivered();
            return;
        }
        if (!mqtt_connected() || now < boot_next_try_) {
            return;
        }
        if (!clock_is_set() && now < kBootDiagWaitForClockS) {
            return;  // preferably with an accurate ts
        }
        boot_msg_id_ = mqtt_publish("diag", diag_boot_json(cfg_).c_str(), false);
        boot_next_try_ = now + kBootDiagRetryS;
    }

    void send_periodic_diag(uint32_t now)
    {
        if (!mqtt_connected() || now - diag_last_ < static_cast<uint32_t>(cfg_.periodic_diag_s)) {
            return;
        }
        diag_last_ = now;
        mqtt_publish("diag", diag_periodic_json(cfg_, "periodic").c_str(), false);
    }

    void handle_commands(uint32_t now)
    {
        CommandMsg msg;
        while (xQueueReceive(commands_, &msg, 0) == pdTRUE) {
            const Command c = command_parse(msg.json, cfg_);
            switch (c.op) {
            case CommandOp::Ping:
                mqtt_publish("diag", diag_periodic_json(cfg_, "ping").c_str(), false);
                break;
            case CommandOp::Reboot:
                ESP_LOGW(TAG, "reboot requested");
                reboot_at_ = now + 2;
                break;
            case CommandOp::Ota:
                ota_request(cfg_.ota_manifest_url, c.request_id);
                break;
            case CommandOp::Sps30Diag:
                handle_sps30(c.sps30);
                break;
            case CommandOp::None:
                ESP_LOGW(TAG, "command rejected: %s", c.rejected.c_str());
                break;
            }
        }
        if (reboot_at_ != 0 && now >= reboot_at_) {
            diag_restart("command");
        }
    }

    void handle_sps30(const Sps30Request& r)
    {
        // These checks do not consume the seq (as in MicroPython).
        if (!sampler_has_sps30()) {
            ESP_LOGW(TAG, "sps30_diag rejected: no sps30 in device.sensors");
            return;
        }
        if (!sampler_sps30_can_queue()) {
            ESP_LOGW(TAG, "sps30_diag rejected: previous request not taken yet");
            return;
        }
        if (!sps30_seq_accept(r.seq)) {
            ESP_LOGW(TAG, "sps30_diag rejected: seq %ld not greater than the last one (or NVS error)",
                     static_cast<long>(r.seq));
            return;
        }
        sampler_sps30_request(r);
    }

    // {"device","ts","fw","kind":"sps30_diag","sensor_diagnostics":{"Sps30Sensor":{...}}}
    std::string wrap_sps30_report(const std::string& report)
    {
        cJSON* root = cJSON_CreateObject();
        cJSON_AddStringToObject(root, "device", cfg_.uid.c_str());
        if (clock_is_set()) {
            cJSON_AddNumberToObject(root, "ts", static_cast<double>(clock_now()));
        }
        cJSON_AddStringToObject(root, "fw", esp_app_get_description()->version);
        cJSON_AddStringToObject(root, "kind", "sps30_diag");
        cJSON* sd = cJSON_AddObjectToObject(root, "sensor_diagnostics");
        cJSON_AddItemToObject(sd, "Sps30Sensor", cJSON_CreateRaw(report.c_str()));
        std::string out;
        char* text = cJSON_PrintUnformatted(root);
        if (text != nullptr) {
            out = text;
            cJSON_free(text);
        }
        cJSON_Delete(root);
        return out;
    }

    void send_sps30_report(uint32_t now)
    {
        if (sps30_report_.empty()) {
            std::string report;
            if (!sampler_sps30_take_report(report)) {
                return;
            }
            sps30_report_ = wrap_sps30_report(report);
            if (sps30_report_.empty()) {
                sampler_sps30_delivered(false);
                return;
            }
            sps30_attempts_ = 0;
            sps30_msg_id_ = -1;
            sps30_next_try_ = now;
        }
        // Delivered = acknowledged by the broker (QoS 1).
        if (sps30_msg_id_ > 0 && mqtt_acked(sps30_msg_id_)) {
            sampler_sps30_delivered(true);
            sps30_report_.clear();
            return;
        }
        if (now < sps30_next_try_) {
            return;
        }
        if (sps30_attempts_ >= kSps30ReportAttempts) {
            ESP_LOGW(TAG, "sps30_diag report not delivered, dropped");
            sampler_sps30_delivered(false);
            sps30_report_.clear();
            return;
        }
        sps30_msg_id_ = mqtt_publish("diag", sps30_report_.c_str(), false);
        ++sps30_attempts_;
        sps30_next_try_ = now + kSps30ReportRetryS;
    }

    void check_health(uint32_t now)
    {
        if (ota_running()) {
            if (ota_running_seconds() > kOtaMaxSeconds) {
                diag_restart("ota_hang");
            }
            return;
        }
        const uint32_t limit = static_cast<uint32_t>(cfg_.no_publish_reboot_min) * 60;
        if (mqtt_seconds_since_ack() > limit) {
            ESP_LOGE(TAG, "no confirmed MQTT publish for %u s", static_cast<unsigned>(limit));
            diag_restart("no_mqtt_ack");
        }
    }

    void check_wifi(uint32_t now)
    {
        if (ota_running()) {
            return;  // the OTA has its own time limit (kOtaMaxSeconds)
        }
        switch (wifi_watchdog_.tick(now, wifi_connected(), wifi_failed_attempts(), wifi_last_activity_s())) {
        case WifiAction::Kick:
            wifi_kick();
            break;
        case WifiAction::RestartInterface:
            wifi_restart_interface();
            break;
        case WifiAction::Reboot:
            ESP_LOGE(TAG, "no Wi-Fi for %u s", static_cast<unsigned>(wifi_watchdog_.down_seconds(now)));
            diag_restart("wifi_watchdog");
        case WifiAction::None:
            break;
        }
    }

    void update_led()
    {
        LedMode mode = LedMode::Startup;
        if (ota_running()) {
            mode = LedMode::Ota;
        } else if (!wifi_connected()) {
            mode = LedMode::WifiFail;
        } else if (led_has_aqi()) {
            mode = LedMode::Aqi;
        }
        led_set_mode(mode);
        led_tick();
    }

    const AppConfig& cfg_;
    QueueHandle_t minutes_;
    QueueHandle_t commands_;

    AverageWindow agg_;
    int64_t agg_start_ = -1;
    AverageWindow sc_;
    uint32_t sc_last_ = 0;
    uint32_t diag_last_ = 0;

    int boot_msg_id_ = -1;
    bool boot_delivered_ = false;
    uint32_t boot_next_try_ = 0;
    uint32_t reboot_at_ = 0;
    WifiWatchdog wifi_watchdog_;

    std::string sps30_report_;
    int sps30_attempts_ = 0;
    int sps30_msg_id_ = -1;
    uint32_t sps30_next_try_ = 0;
};

void init_nvs()
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
}

// Hostname from the uid: only [a-z0-9-], at most 31 characters.
std::string hostname_from(const std::string& uid)
{
    std::string h;
    for (char c : uid) {
        if (h.size() >= 31) {
            break;
        }
        if (c >= 'A' && c <= 'Z') {
            c = static_cast<char>(c - 'A' + 'a');
        }
        h += ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) ? c : '-';
    }
    return h.empty() ? "pengy" : h;
}

// Without a valid config the device cannot send anything: the LED blinks red rapidly.
// If this is a trial boot after OTA, ota_trial_tick rolls back to the previous version.
[[noreturn]] void config_error_loop(const std::string& error)
{
    AppConfig defaults;
    led_init(board_resolve(defaults).led_pin, defaults);
    led_set_mode(LedMode::ConfigError);
    for (;;) {
        ESP_LOGE(TAG, "CONFIG ERROR: %s (see README: config/device/config.json)", error.c_str());
        for (int i = 0; i < 50; ++i) {
            esp_task_wdt_reset();
            ota_trial_tick(false, uptime_s());
            led_tick();
            vTaskDelay(pdMS_TO_TICKS(200));
        }
    }
}

AppConfig g_config;  // lives until the end of execution; App holds a reference

}  // namespace

extern "C" void app_main(void)
{
    ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));
    init_nvs();
    diag_init();
    ota_init();

    std::string error;
    if (!config_load(g_config, error)) {
        config_error_loop(error);
    }

    const BoardPins pins = board_resolve(g_config);
    led_init(pins.led_pin, g_config);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    wifi_start(g_config.wifi_ssid.c_str(), g_config.wifi_password.c_str(), hostname_from(g_config.uid).c_str());
    clock_start();

    QueueHandle_t minutes = xQueueCreate(4, sizeof(Record));
    QueueHandle_t commands = xQueueCreate(4, sizeof(CommandMsg));
    sampler_start(g_config, pins, minutes);
    if (g_config.sc_enabled) {
        sc_start(g_config);
    }

    static App app(g_config, minutes, commands);
    app.run();
}
