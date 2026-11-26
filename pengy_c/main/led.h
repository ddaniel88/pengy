// RGB LED (WS2812/NeoPixel) via RMT. Colors and night dimming as in the
// MicroPython version. If the board has no LED (pin -1), all functions do nothing.
#pragma once

#include "app_config.h"

enum class LedMode {
    Startup,      // blue until the first measurement arrives
    Aqi,          // color according to air quality
    WifiFail,     // blinking red
    Ota,          // blinking red/blue
    ConfigError,  // fast blinking red
};

void led_init(int gpio, const AppConfig& cfg);
void led_set_mode(LedMode mode);
void led_set_aqi(int level);  // 0..5, or -1 when the minute has no PM
bool led_has_aqi();
void led_tick();              // from the main loop, ~5x per second
