#include "diag.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "cJSON.h"
#include "clock.h"
#include "esp_app_desc.h"
#include "esp_attr.h"
#include "esp_core_dump.h"
#include "esp_heap_caps.h"
#include "esp_idf_version.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "mqtt_link.h"
#include "ota_update.h"
#include "sampler.h"
#include "sdkconfig.h"
#include "sensor_community.h"
#include "wifi_link.h"

namespace {

const char* TAG = "diag";

esp_reset_reason_t s_reason = ESP_RST_UNKNOWN;
bool s_has_coredump = false;

// Why the firmware restarted itself (diag_restart). RTC memory survives a software
// restart but not a power loss; the magic number tells a real value from garbage.
constexpr uint32_t kRestartMagic = 0x50524254;  // "PRBT"
RTC_NOINIT_ATTR uint32_t s_restart_magic;
RTC_NOINIT_ATTR char s_restart_why[24];
char s_restart_by[24] = "";  // value from the previous run, for the boot diag

const char* reason_name(esp_reset_reason_t r)
{
    switch (r) {
    case ESP_RST_POWERON: return "power_on";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_EXT: return "external";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_INT_WDT: return "interrupt_wdt";
    case ESP_RST_TASK_WDT: return "task_wdt";
    case ESP_RST_WDT: return "other_wdt";
    case ESP_RST_DEEPSLEEP: return "deep_sleep";
    case ESP_RST_SDIO: return "sdio";
    default: return "unknown";
    }
}

// Same numbers as machine.reset_cause() in the MicroPython version, so that old
// database queries keep working: 1 power-on/brownout, 2 external, 3 WDT, 5 software/crash.
int legacy_cause(esp_reset_reason_t r)
{
    switch (r) {
    case ESP_RST_POWERON:
    case ESP_RST_BROWNOUT: return 1;
    case ESP_RST_EXT: return 2;
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return 3;
    case ESP_RST_DEEPSLEEP: return 4;
    case ESP_RST_SW:
    case ESP_RST_PANIC: return 5;
    default: return 0;
    }
}

void add_common(cJSON* root, const AppConfig& cfg, const char* kind)
{
    cJSON_AddStringToObject(root, "device", cfg.uid.c_str());
    if (clock_is_set()) {
        cJSON_AddNumberToObject(root, "ts", static_cast<double>(clock_now()));
    }
    cJSON_AddStringToObject(root, "fw", esp_app_get_description()->version);
    cJSON_AddStringToObject(root, "kind", kind);
    cJSON_AddNumberToObject(root, "uptime_ms", static_cast<double>(esp_timer_get_time() / 1000));
    cJSON_AddNumberToObject(root, "heap_free", heap_caps_get_free_size(MALLOC_CAP_DEFAULT));
    cJSON_AddNumberToObject(root, "heap_min_free", heap_caps_get_minimum_free_size(MALLOC_CAP_DEFAULT));
    cJSON_AddNumberToObject(root, "heap_internal_free", heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
    cJSON_AddNumberToObject(root, "heap_internal_largest", heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL));
    cJSON_AddNumberToObject(root, "rssi", wifi_rssi());
}

void add_coredump(cJSON* root)
{
#if CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH && CONFIG_ESP_COREDUMP_DATA_FORMAT_ELF
    esp_core_dump_summary_t* sum = static_cast<esp_core_dump_summary_t*>(calloc(1, sizeof(esp_core_dump_summary_t)));
    if (sum == nullptr) {
        return;
    }
    if (esp_core_dump_get_summary(sum) == ESP_OK) {
        cJSON* crash = cJSON_AddObjectToObject(root, "crash");
        cJSON_AddStringToObject(crash, "task", sum->exc_task);
        char hex[12];
        std::snprintf(hex, sizeof hex, "0x%08x", static_cast<unsigned>(sum->exc_pc));
        cJSON_AddStringToObject(crash, "pc", hex);
#if CONFIG_IDF_TARGET_ARCH_XTENSA
        cJSON_AddNumberToObject(crash, "cause", sum->ex_info.exc_cause);
        cJSON* bt = cJSON_AddArrayToObject(crash, "backtrace");
        for (uint32_t i = 0; i < sum->exc_bt_info.depth && i < 16; ++i) {
            std::snprintf(hex, sizeof hex, "0x%08x", static_cast<unsigned>(sum->exc_bt_info.bt[i]));
            cJSON_AddItemToArray(bt, cJSON_CreateString(hex));
        }
#endif
    }
    free(sum);
#endif
}

std::string print(cJSON* root)
{
    std::string out;
    char* text = cJSON_PrintUnformatted(root);
    if (text != nullptr) {
        out = text;
        cJSON_free(text);
    }
    cJSON_Delete(root);
    return out;
}

}  // namespace

void diag_init()
{
    s_reason = esp_reset_reason();
    if (s_reason == ESP_RST_SW && s_restart_magic == kRestartMagic) {
        std::memcpy(s_restart_by, s_restart_why, sizeof s_restart_by);
        s_restart_by[sizeof s_restart_by - 1] = '\0';
    }
    s_restart_magic = 0;
    s_has_coredump = (esp_core_dump_image_check() == ESP_OK);
    ESP_LOGI(TAG, "reset reason: %s%s%s, core dump: %s", reason_name(s_reason), s_restart_by[0] ? " by " : "",
             s_restart_by, s_has_coredump ? "yes" : "no");
}

void diag_restart(const char* why)
{
    std::strncpy(s_restart_why, why, sizeof s_restart_why - 1);
    s_restart_why[sizeof s_restart_why - 1] = '\0';
    s_restart_magic = kRestartMagic;
    ESP_LOGE(TAG, "restarting: %s", why);
    esp_restart();
}

std::string diag_boot_json(const AppConfig& cfg)
{
    cJSON* root = cJSON_CreateObject();
    add_common(root, cfg, "boot");
    cJSON_AddNumberToObject(root, "reset_cause", legacy_cause(s_reason));
    cJSON_AddStringToObject(root, "reset_reason", reason_name(s_reason));
    if (s_restart_by[0] != '\0') {
        cJSON_AddStringToObject(root, "restart_by", s_restart_by);
    }
    cJSON_AddStringToObject(root, "chip", CONFIG_IDF_TARGET);
    cJSON_AddStringToObject(root, "board", cfg.board.c_str());
    cJSON_AddStringToObject(root, "idf", esp_get_idf_version());
    cJSON_AddStringToObject(root, "partition", esp_ota_get_running_partition()->label);
    cJSON_AddStringToObject(root, "ota_state", ota_app_state());
    if (ota_last_invalid_version()[0] != '\0') {
        cJSON_AddStringToObject(root, "ota_last_invalid", ota_last_invalid_version());
    }
    if (s_has_coredump) {
        add_coredump(root);
    }
    return print(root);
}

std::string diag_periodic_json(const AppConfig& cfg, const char* kind)
{
    cJSON* root = cJSON_CreateObject();
    add_common(root, cfg, kind);
    cJSON_AddNumberToObject(root, "reset_cause_last", legacy_cause(s_reason));
    cJSON_AddStringToObject(root, "reset_reason_last", reason_name(s_reason));
    cJSON_AddNumberToObject(root, "wifi_disconnects", wifi_disconnects());
    cJSON_AddNumberToObject(root, "wifi_failed", wifi_failed_attempts());
    cJSON_AddNumberToObject(root, "wifi_iface_restarts", wifi_interface_restarts());
    cJSON_AddNumberToObject(root, "wifi_last_reason", wifi_last_reason());
    cJSON_AddNumberToObject(root, "mqtt_disconnects", mqtt_disconnects());
    cJSON_AddNumberToObject(root, "mqtt_dropped", mqtt_dropped());
    cJSON_AddNumberToObject(root, "mqtt_enqueued", mqtt_enqueued_count());
    cJSON_AddNumberToObject(root, "mqtt_acked", mqtt_acked_count());
    cJSON_AddNumberToObject(root, "mqtt_expired", mqtt_expired_count());
    cJSON_AddNumberToObject(root, "sc_ok", sc_ok_count());
    cJSON_AddNumberToObject(root, "sc_fail", sc_fail_count());

    const SensorStatus* list = nullptr;
    const int n = sampler_status(&list);
    cJSON* sensors = cJSON_AddObjectToObject(root, "sensors");
    for (int i = 0; i < n; ++i) {
        cJSON* s = cJSON_AddObjectToObject(sensors, list[i].name);
        cJSON_AddBoolToObject(s, "started", list[i].started);
        cJSON_AddNumberToObject(s, "ok", list[i].ok);
        cJSON_AddNumberToObject(s, "no_data", list[i].no_data);
        cJSON_AddNumberToObject(s, "errors", list[i].errors);
        cJSON_AddNumberToObject(s, "restarts", list[i].restarts);
    }
    return print(root);
}

void diag_boot_delivered()
{
    if (s_has_coredump) {
        esp_core_dump_image_erase();
        s_has_coredump = false;
        ESP_LOGI(TAG, "core dump reported and erased");
    }
}
