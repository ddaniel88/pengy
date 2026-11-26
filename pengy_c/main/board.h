// Pins per board. device.board from config.json selects the profile;
// device.i2c_sda / i2c_scl / led_pin can override it.
#pragma once

#include "app_config.h"

struct BoardPins {
    const char* id;
    int i2c_port;
    int i2c_sda;
    int i2c_scl;
    int led_pin;    // WS2812 (NeoPixel), -1 = none
    int uart_num;   // for SDS011
    int uart_tx;
    int uart_rx;
};

BoardPins board_resolve(const AppConfig& cfg);
