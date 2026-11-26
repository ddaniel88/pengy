#include "board.h"

#include "esp_log.h"
#include "sdkconfig.h"

namespace {

const char* TAG = "board";

// ESP32-S3 N16R8 DevKit: NeoPixel on GPIO 48. GPIO 35-37 are taken by PSRAM,
// GPIO 19/20 are USB. SDS011 on UART1, TX 17 / RX 18.
const BoardPins kS3 = {"esp32s3_n16r8", 0, 4, 5, 48, 1, 17, 18};

// Classic ESP32 devkit: no RGB LED on the board. GPIO 6-11 are flash.
// SDS011 on UART2, TX 17 / RX 16.
const BoardPins kEsp32 = {"esp32d", 0, 4, 5, -1, 2, 17, 16};

// LOLIN C3 Mini (kept for completeness; not the main target).
const BoardPins kC3 = {"c3_lolin", 0, 4, 5, 7, 1, 21, 20};

BoardPins default_for_chip()
{
#if CONFIG_IDF_TARGET_ESP32S3
    return kS3;
#elif CONFIG_IDF_TARGET_ESP32C3
    return kC3;
#else
    return kEsp32;
#endif
}

}  // namespace

BoardPins board_resolve(const AppConfig& cfg)
{
    BoardPins pins = default_for_chip();
    if (cfg.board == "esp32s3_n16r8" || cfg.board == "s3_n16r8" || cfg.board == "esp32s3") {
        pins = kS3;
    } else if (cfg.board == "esp32d" || cfg.board == "esp32") {
        pins = kEsp32;
    } else if (cfg.board == "c3_lolin") {
        pins = kC3;
    } else {
        ESP_LOGW(TAG, "unknown board '%s', using chip default '%s'", cfg.board.c_str(), pins.id);
    }

    if (cfg.i2c_sda >= 0) {
        pins.i2c_sda = cfg.i2c_sda;
    }
    if (cfg.i2c_scl >= 0) {
        pins.i2c_scl = cfg.i2c_scl;
    }
    if (cfg.led_pin != -2) {
        pins.led_pin = cfg.led_pin;
    }

    ESP_LOGI(TAG, "profile=%s i2c sda=%d scl=%d led=%d", pins.id, pins.i2c_sda, pins.i2c_scl, pins.led_pin);
    return pins;
}
