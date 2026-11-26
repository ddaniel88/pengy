// Wi-Fi station. Reconnecting happens on its own, with a 1 s -> 60 s pause;
// the main loop does not need to do anything.
#pragma once

#include <cstdint>

void wifi_start(const char* ssid, const char* password, const char* hostname);
bool wifi_connected();
int wifi_rssi();                 // 0 if not connected
uint32_t wifi_disconnects();     // number of disconnects since boot
