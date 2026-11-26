#include "sensor_community.h"

#include <atomic>
#include <cstdio>
#include <cstring>
#include <string>

#include "cJSON.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "ota_update.h"
#include "wifi_link.h"

namespace {

const char* TAG = "sc";

struct Settings {
    std::string url;
    std::string sensor_id;
    std::string software_version;
    int timeout_ms = 5000;
    bool pressure_pa = false;
};

Settings s_cfg;
QueueHandle_t s_queue = nullptr;
std::atomic<uint32_t> s_ok{0};
std::atomic<uint32_t> s_fail{0};

void add_value(cJSON* list, const char* type, double v)
{
    char text[24];
    std::snprintf(text, sizeof text, "%.2f", v);
    cJSON* item = cJSON_CreateObject();
    cJSON_AddStringToObject(item, "value_type", type);
    cJSON_AddStringToObject(item, "value", text);
    cJSON_AddItemToArray(list, item);
}

bool post(const char* x_pin, cJSON* values)
{
    cJSON* root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "software_version", s_cfg.software_version.c_str());
    cJSON_AddItemToObject(root, "sensordatavalues", values);
    char* body = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    if (body == nullptr) {
        return false;
    }

    esp_http_client_config_t cfg = {};
    cfg.url = s_cfg.url.c_str();
    cfg.method = HTTP_METHOD_POST;
    cfg.timeout_ms = s_cfg.timeout_ms;
    if (s_cfg.url.rfind("https://", 0) == 0) {
        cfg.crt_bundle_attach = esp_crt_bundle_attach;
    }

    bool ok = false;
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (c != nullptr) {
        esp_http_client_set_header(c, "Content-Type", "application/json");
        esp_http_client_set_header(c, "X-Pin", x_pin);
        esp_http_client_set_header(c, "X-Sensor", s_cfg.sensor_id.c_str());
        esp_http_client_set_post_field(c, body, static_cast<int>(std::strlen(body)));
        const esp_err_t err = esp_http_client_perform(c);
        const int status = esp_http_client_get_status_code(c);
        ok = (err == ESP_OK) && (status == 200 || status == 201);
        ESP_LOGI(TAG, "X-Pin %s -> %s, HTTP %d", x_pin, esp_err_to_name(err), status);
        esp_http_client_cleanup(c);
    }
    cJSON_free(body);
    return ok;
}

void count(bool ok)
{
    if (ok) {
        ++s_ok;
    } else {
        ++s_fail;
    }
}

void send(const Record& r)
{
    if (r.has_pm()) {
        cJSON* v = cJSON_CreateArray();
        if (r.has_field(Field::Pm1)) {
            add_value(v, "P0", r.get(Field::Pm1));
        }
        if (r.has_field(Field::Pm25)) {
            add_value(v, "P2", r.get(Field::Pm25));
        }
        if (r.has_field(Field::Pm10)) {
            add_value(v, "P1", r.get(Field::Pm10));
        }
        if (r.has_field(Field::Pm4)) {
            add_value(v, "P4", r.get(Field::Pm4));
        }
        count(post("1", v));
    }

    const bool meteo = r.has_field(Field::Temperature) || r.has_field(Field::Humidity) ||
                       r.has_field(Field::Pressure);
    if (meteo) {
        cJSON* v = cJSON_CreateArray();
        if (r.has_field(Field::Temperature)) {
            add_value(v, "temperature", r.get(Field::Temperature));
        }
        if (r.has_field(Field::Humidity)) {
            add_value(v, "humidity", r.get(Field::Humidity));
        }
        if (r.has_field(Field::Pressure)) {
            const double hpa = r.get(Field::Pressure);
            add_value(v, "pressure", s_cfg.pressure_pa ? hpa * 100.0 : hpa);
        }
        count(post("11", v));
    }
}

void task(void*)
{
    Record r;
    for (;;) {
        if (xQueueReceive(s_queue, &r, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        if (!wifi_connected() || ota_running()) {
            ++s_fail;
            continue;
        }
        send(r);
    }
}

}  // namespace

void sc_start(const AppConfig& cfg)
{
    s_cfg.url = cfg.sc_url;
    s_cfg.sensor_id = cfg.sc_sensor_id;
    s_cfg.software_version = cfg.sc_software_version;
    s_cfg.timeout_ms = cfg.sc_timeout_s * 1000;
    s_cfg.pressure_pa = cfg.sc_pressure_pa;
    s_queue = xQueueCreate(1, sizeof(Record));
    xTaskCreate(task, "sc", 8192, nullptr, 3, nullptr);
}

void sc_submit(const Record& average)
{
    if (s_queue != nullptr) {
        xQueueOverwrite(s_queue, &average);
    }
}

uint32_t sc_ok_count()
{
    return s_ok;
}

uint32_t sc_fail_count()
{
    return s_fail;
}
