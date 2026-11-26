#include "led.h"

#include <cstdint>

#include "clock.h"
#include "driver/rmt_tx.h"
#include "esp_log.h"
#include "esp_timer.h"

namespace {

const char* TAG = "led";

struct Rgb {
    uint8_t r, g, b;
    bool operator==(const Rgb& o) const { return r == o.r && g == o.g && b == o.b; }
};

const Rgb kOff = {0, 0, 0};
const Rgb kStartup = {0, 0, 80};
const Rgb kRed = {150, 0, 0};
const Rgb kBlue = {0, 0, 150};
const Rgb kWifiFail = {220, 0, 0};
const Rgb kAqi[6] = {
    {0, 200, 120},   // good
    {0, 160, 40},    // acceptable
    {200, 180, 0},   // moderate
    {150, 27, 0},    // poor
    {150, 0, 0},     // very poor
    {150, 0, 90},    // extremely poor
};

rmt_channel_handle_t s_chan = nullptr;
rmt_encoder_handle_t s_encoder = nullptr;
uint8_t s_grb[3] = {};
bool s_enabled = false;

LedMode s_mode = LedMode::Startup;
int s_aqi = -1;
Rgb s_shown = {1, 1, 1};  // nothing shown yet
int s_percent = 10;       // dimmed until the clock is checked
int64_t s_brightness_checked_us = -1;

bool s_night_dim = true;
int s_night_start = 17;
int s_night_end = 6;
int s_night_percent = 10;

void write(const Rgb& c)
{
    s_grb[0] = static_cast<uint8_t>(c.g * s_percent / 100);
    s_grb[1] = static_cast<uint8_t>(c.r * s_percent / 100);
    s_grb[2] = static_cast<uint8_t>(c.b * s_percent / 100);
    rmt_transmit_config_t tx = {};
    if (rmt_transmit(s_chan, s_encoder, s_grb, sizeof s_grb, &tx) == ESP_OK) {
        rmt_tx_wait_all_done(s_chan, 50);
    }
}

void refresh_brightness(int64_t now_us)
{
    if (s_brightness_checked_us >= 0 && now_us - s_brightness_checked_us < 30LL * 1000000) {
        return;
    }
    s_brightness_checked_us = now_us;

    int percent = 100;
    if (s_night_dim) {
        percent = s_night_percent;  // clock not set -> stays dimmed
        int hour;
        if (clock_utc_hour(hour)) {
            bool night;
            if (s_night_start == s_night_end) {
                night = true;
            } else if (s_night_start > s_night_end) {
                night = hour >= s_night_start || hour < s_night_end;
            } else {
                night = hour >= s_night_start && hour < s_night_end;
            }
            percent = night ? s_night_percent : 100;
        }
    }
    if (percent != s_percent) {
        s_percent = percent;
        s_shown = {1, 1, 1};  // forces a rewrite
    }
}

Rgb desired(int64_t now_us)
{
    const int64_t ms = now_us / 1000;
    switch (s_mode) {
    case LedMode::Ota: return ((ms / 200) % 2) ? kRed : kBlue;
    case LedMode::ConfigError: return ((ms / 200) % 2) ? kRed : kOff;
    case LedMode::WifiFail: return ((ms / 1000) % 2) ? kWifiFail : kOff;
    case LedMode::Aqi: return (s_aqi >= 0 && s_aqi <= 5) ? kAqi[s_aqi] : kStartup;
    case LedMode::Startup:
    default: return kStartup;
    }
}

}  // namespace

void led_init(int gpio, const AppConfig& cfg)
{
    s_night_dim = cfg.led_night_dim;
    s_night_start = cfg.led_night_start_utc;
    s_night_end = cfg.led_night_end_utc;
    s_night_percent = cfg.led_night_percent;
    if (gpio < 0) {
        return;
    }

    rmt_tx_channel_config_t ch = {};
    ch.gpio_num = static_cast<gpio_num_t>(gpio);
    ch.clk_src = RMT_CLK_SRC_DEFAULT;
    ch.resolution_hz = 10 * 1000 * 1000;  // 1 tick = 0.1 µs
    ch.mem_block_symbols = 64;
    ch.trans_queue_depth = 2;
    if (rmt_new_tx_channel(&ch, &s_chan) != ESP_OK) {
        ESP_LOGW(TAG, "RMT channel failed, LED disabled");
        return;
    }

    // WS2812: bit 0 = 0.3 µs high + 0.9 µs low, bit 1 = 0.9 µs + 0.3 µs
    rmt_bytes_encoder_config_t enc = {};
    enc.bit0.level0 = 1;
    enc.bit0.duration0 = 3;
    enc.bit0.level1 = 0;
    enc.bit0.duration1 = 9;
    enc.bit1.level0 = 1;
    enc.bit1.duration0 = 9;
    enc.bit1.level1 = 0;
    enc.bit1.duration1 = 3;
    enc.flags.msb_first = 1;
    if (rmt_new_bytes_encoder(&enc, &s_encoder) != ESP_OK || rmt_enable(s_chan) != ESP_OK) {
        ESP_LOGW(TAG, "RMT encoder failed, LED disabled");
        return;
    }
    s_enabled = true;
    led_tick();
}

void led_set_mode(LedMode mode)
{
    s_mode = mode;
}

void led_set_aqi(int level)
{
    s_aqi = level;
}

bool led_has_aqi()
{
    return s_aqi >= 0;
}

void led_tick()
{
    if (!s_enabled) {
        return;
    }
    const int64_t now = esp_timer_get_time();
    refresh_brightness(now);
    const Rgb c = desired(now);
    if (!(c == s_shown)) {
        write(c);
        s_shown = c;
    }
}
