#include "sampler.h"

#include "clock.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/task.h"
#include "logic/minute_window.h"
#include "sensors/bme280.h"
#include "sensors/i2c_bus.h"
#include "sensors/sds011.h"
#include "sensors/sen55.h"
#include "sensors/sps30.h"

namespace {

const char* TAG = "sampler";

constexpr uint32_t kRestartAfterErrors = 10;  // consecutive errors before calling begin() again
constexpr int64_t kBeginRetryUs = 30LL * 1000000;

struct Ctx {
    QueueHandle_t out = nullptr;
    int interval_s = 3;
    bool trim = true;
    int min_samples = 3;
};

Ctx s_ctx;
I2cBus s_bus;
Sensor* s_sensors[kMaxSensors] = {};
SensorStatus s_status[kMaxSensors];
uint32_t s_consecutive_errors[kMaxSensors] = {};
int64_t s_last_begin_us[kMaxSensors] = {};
int s_count = 0;
MinuteWindow s_window;

bool needs_i2c(const AppConfig& cfg)
{
    for (const auto& name : cfg.sensors) {
        if (name == "sps30" || name == "sen55" || name == "bme280") {
            return true;
        }
    }
    return false;
}

void create_sensors(const AppConfig& cfg, const BoardPins& pins)
{
    if (needs_i2c(cfg) && !s_bus.init(pins.i2c_port, pins.i2c_sda, pins.i2c_scl)) {
        ESP_LOGE(TAG, "I2C init failed; I2C sensors disabled");
    }
    for (const auto& name : cfg.sensors) {
        if (s_count >= kMaxSensors) {
            break;
        }
        Sensor* s = nullptr;
        if (name == "sps30" && s_bus.ready()) {
            s = new Sps30(s_bus);
        } else if (name == "sen55" && s_bus.ready()) {
            s = new Sen55(s_bus);
        } else if (name == "bme280" && s_bus.ready()) {
            s = new Bme280(s_bus, static_cast<uint8_t>(cfg.bme280_address));
        } else if (name == "sds011") {
            s = new Sds011(pins.uart_num, pins.uart_tx, pins.uart_rx, cfg.sds011_duty);
        } else {
            ESP_LOGW(TAG, "unknown or unavailable sensor '%s'", name.c_str());
        }
        if (s == nullptr) {
            continue;
        }
        s_sensors[s_count] = s;
        s_status[s_count].name = s->name();
        ++s_count;
    }
}

void try_begin(int i, int64_t now_us)
{
    s_last_begin_us[i] = now_us;
    s_status[i].started = s_sensors[i]->begin();
    s_consecutive_errors[i] = 0;
    ESP_LOGI(TAG, "%s begin: %s", s_status[i].name, s_status[i].started ? "ok" : "no response");
}

// One sample from all sensors. If two sensors provide the same field, the first one in config order wins.
Sample read_all(int64_t now_us)
{
    Sample merged;
    for (int i = 0; i < s_count; ++i) {
        SensorStatus& st = s_status[i];
        if (!st.started) {
            if (now_us - s_last_begin_us[i] >= kBeginRetryUs) {
                try_begin(i, now_us);
            }
            continue;
        }
        Sample one;
        const ReadResult r = s_sensors[i]->read(one);
        if (r == ReadResult::Ok) {
            ++st.ok;
            s_consecutive_errors[i] = 0;
            for (int f = 0; f < kFieldCount; ++f) {
                if (one.has[f] && !merged.has[f]) {
                    merged.set(static_cast<Field>(f), one.value[f]);
                }
            }
        } else if (r == ReadResult::NoData) {
            ++st.no_data;
        } else {
            ++st.errors;
            if (++s_consecutive_errors[i] >= kRestartAfterErrors) {
                ESP_LOGW(TAG, "%s: %u errors in a row, restarting sensor", st.name,
                         static_cast<unsigned>(s_consecutive_errors[i]));
                ++st.restarts;
                try_begin(i, now_us);
            }
        }
    }
    return merged;
}

void task(void*)
{
    esp_task_wdt_add(nullptr);
    for (int i = 0; i < s_count; ++i) {
        try_begin(i, esp_timer_get_time());
    }

    int64_t current_minute = -1;
    bool partial = true;  // the first minute after the clock is set is not complete; it is not sent
    TickType_t last_wake = xTaskGetTickCount();

    for (;;) {
        esp_task_wdt_reset();

        if (!clock_is_set()) {
            // Without an accurate clock there are no minute boundaries; don't pile up old samples.
            if (s_window.samples() >= 60) {
                s_window.reset();
            }
            current_minute = -1;
            partial = true;
        } else {
            const int64_t minute = clock_now() / 60;
            if (current_minute < 0) {
                current_minute = minute;
                s_window.reset();
            } else if (minute != current_minute) {
                Record r = s_window.close(s_ctx.trim);
                r.ts = current_minute * 60;
                if (!partial && r.count >= s_ctx.min_samples && r.has_any()) {
                    if (xQueueSend(s_ctx.out, &r, 0) != pdTRUE) {
                        ESP_LOGW(TAG, "minute queue full, dropped");
                    }
                }
                s_window.reset();
                current_minute = minute;
                partial = false;
            }
        }

        const Sample s = read_all(esp_timer_get_time());
        if (!s.empty()) {
            s_window.add(s);
        }

        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(s_ctx.interval_s * 1000));
    }
}

}  // namespace

void sampler_start(const AppConfig& cfg, const BoardPins& pins, QueueHandle_t out_queue)
{
    s_ctx.out = out_queue;
    s_ctx.interval_s = cfg.sample_interval_s;
    s_ctx.trim = cfg.trim;
    s_ctx.min_samples = cfg.min_samples_per_minute;
    s_window.reset();
    create_sensors(cfg, pins);
    if (s_count == 0) {
        ESP_LOGW(TAG, "no sensors configured (device.sensors)");
    }
    xTaskCreate(task, "sampler", 4096, nullptr, 5, nullptr);
}

int sampler_status(const SensorStatus** list)
{
    *list = s_status;
    return s_count;
}
