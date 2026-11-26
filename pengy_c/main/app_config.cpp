#include "app_config.h"

#include <cstdio>
#include <cstdlib>

#include "cJSON.h"
#include "esp_log.h"
#include "esp_spiffs.h"

namespace {

const char* TAG = "config";
const char* kPath = "/cfg/config.json";
constexpr long kMaxSize = 16 * 1024;

const cJSON* obj(const cJSON* parent, const char* key)
{
    const cJSON* o = cJSON_GetObjectItemCaseSensitive(parent, key);
    return cJSON_IsObject(o) ? o : nullptr;
}

void get_str(const cJSON* parent, const char* key, std::string& out)
{
    const cJSON* v = cJSON_GetObjectItemCaseSensitive(parent, key);
    if (cJSON_IsString(v) && v->valuestring != nullptr) {
        out = v->valuestring;
    }
}

void get_int(const cJSON* parent, const char* key, int& out, int min, int max)
{
    const cJSON* v = cJSON_GetObjectItemCaseSensitive(parent, key);
    if (cJSON_IsNumber(v)) {
        const int n = static_cast<int>(v->valuedouble);
        if (n >= min && n <= max) {
            out = n;
        }
    }
}

void get_bool(const cJSON* parent, const char* key, bool& out)
{
    const cJSON* v = cJSON_GetObjectItemCaseSensitive(parent, key);
    if (cJSON_IsBool(v)) {
        out = cJSON_IsTrue(v);
    }
}

bool mount()
{
    esp_vfs_spiffs_conf_t conf = {};
    conf.base_path = "/cfg";
    conf.partition_label = "storage";
    conf.max_files = 2;
    conf.format_if_mount_failed = false;
    const esp_err_t err = esp_vfs_spiffs_register(&conf);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_LOGE(TAG, "SPIFFS mount failed: %s", esp_err_to_name(err));
        return false;
    }
    return true;
}

char* read_file(std::string& error)
{
    FILE* f = std::fopen(kPath, "rb");
    if (f == nullptr) {
        error = "config.json not found";
        return nullptr;
    }
    std::fseek(f, 0, SEEK_END);
    const long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    if (size <= 0 || size > kMaxSize) {
        std::fclose(f);
        error = "config.json has invalid size";
        return nullptr;
    }
    char* buf = static_cast<char*>(std::malloc(size + 1));
    if (buf == nullptr) {
        std::fclose(f);
        error = "out of memory";
        return nullptr;
    }
    const size_t n = std::fread(buf, 1, size, f);
    std::fclose(f);
    buf[n] = '\0';
    return buf;
}

void parse(const cJSON* root, AppConfig& c)
{
    if (const cJSON* w = obj(root, "wifi")) {
        get_str(w, "ssid", c.wifi_ssid);
        get_str(w, "password", c.wifi_password);
    }

    if (const cJSON* d = obj(root, "device")) {
        get_str(d, "uid", c.uid);
        get_str(d, "board", c.board);
        const cJSON* list = cJSON_GetObjectItemCaseSensitive(d, "sensors");
        if (cJSON_IsArray(list)) {
            const cJSON* item = nullptr;
            cJSON_ArrayForEach(item, list) {
                if (cJSON_IsString(item)) {
                    c.sensors.push_back(item->valuestring);
                }
            }
        }
        get_int(d, "bme280_address", c.bme280_address, 0x76, 0x77);
        get_int(d, "i2c_sda", c.i2c_sda, 0, 48);
        get_int(d, "i2c_scl", c.i2c_scl, 0, 48);
        get_int(d, "led_pin", c.led_pin, -1, 48);
        get_bool(d, "sds011_duty", c.sds011_duty);
    }

    if (const cJSON* m = obj(root, "mqtt_primary")) {
        get_str(m, "host", c.mqtt_host);
        get_int(m, "port", c.mqtt_port, 1, 65535);
        get_bool(m, "tls", c.mqtt_tls);
        get_str(m, "username", c.mqtt_user);
        get_str(m, "password", c.mqtt_password);
        get_str(m, "base_topic", c.base_topic);
        get_bool(m, "retain", c.mqtt_retain);
        get_int(m, "keepalive_s", c.mqtt_keepalive_s, 10, 1200);
    }

    if (const cJSON* s = obj(root, "sampling")) {
        get_int(s, "sample_interval_s", c.sample_interval_s, 1, 30);
        get_bool(s, "trim", c.trim);
        get_int(s, "agg_window", c.agg_minutes, 1, 60);
        get_int(s, "min_samples_per_minute", c.min_samples_per_minute, 1, 60);
    }

    if (const cJSON* ext = obj(root, "external")) {
        if (const cJSON* sc = obj(ext, "sensor_community")) {
            get_bool(sc, "enabled", c.sc_enabled);
            get_str(sc, "base_url", c.sc_url);
            get_str(sc, "sensor_id", c.sc_sensor_id);
            get_str(sc, "software_version", c.sc_software_version);
            get_int(sc, "interval_seconds", c.sc_interval_s, 145, 3600);
            get_int(sc, "sc_socket_timeout_s", c.sc_timeout_s, 1, 30);
            std::string unit;
            get_str(sc, "pressure_unit", unit);
            c.sc_pressure_pa = (unit == "Pa");
        }
    }

    if (const cJSON* sec = obj(root, "security")) {
        get_bool(sec, "ota_enabled", c.ota_enabled);
        get_str(sec, "ota_token", c.ota_token);
    }

    if (const cJSON* ota = obj(root, "ota")) {
        get_str(ota, "manifest_url", c.ota_manifest_url);
    }

    if (const cJSON* r = obj(root, "recovery")) {
        get_int(r, "periodic_diag_s", c.periodic_diag_s, 60, 86400);
        get_int(r, "no_publish_reboot_min", c.no_publish_reboot_min, 5, 1440);
    }

    if (const cJSON* p = obj(root, "power")) {
        get_int(p, "boot_quiet_s", c.boot_quiet_s, 0, 300);
    }

    if (const cJSON* led = obj(root, "led")) {
        get_bool(led, "night_dim_enabled", c.led_night_dim);
        get_int(led, "night_start_hour_utc", c.led_night_start_utc, 0, 23);
        get_int(led, "night_end_hour_utc", c.led_night_end_utc, 0, 23);
        get_int(led, "night_brightness_percent", c.led_night_percent, 0, 100);
    }
}

}  // namespace

bool config_parse(const char* json, AppConfig& out, std::string& error)
{
    cJSON* root = cJSON_Parse(json);
    if (root == nullptr) {
        error = "config.json is not valid JSON";
        return false;
    }
    parse(root, out);
    cJSON_Delete(root);

    if (out.wifi_ssid.empty()) {
        error = "wifi.ssid missing";
    } else if (out.uid.empty()) {
        error = "device.uid missing";
    } else if (out.mqtt_host.empty()) {
        error = "mqtt_primary.host missing";
    } else if (out.base_topic.empty()) {
        error = "mqtt_primary.base_topic missing";
    } else if (out.sc_enabled && out.sc_sensor_id.empty()) {
        error = "sensor_community.sensor_id missing";
    }
    return error.empty();
}

bool config_load(AppConfig& out, std::string& error)
{
    if (!mount()) {
        error = "storage partition not mounted";
        return false;
    }
    char* text = read_file(error);
    if (text == nullptr) {
        return false;
    }
    const bool ok = config_parse(text, out, error);
    std::free(text);
    if (!ok) {
        return false;
    }

    ESP_LOGI(TAG, "uid=%s board=%s sensors=%d broker=%s:%d tls=%d sc=%d",
             out.uid.c_str(), out.board.c_str(), static_cast<int>(out.sensors.size()),
             out.mqtt_host.c_str(), out.mqtt_port, out.mqtt_tls ? 1 : 0, out.sc_enabled ? 1 : 0);
    return true;
}
