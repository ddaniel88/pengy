// Wi-Fi station. Reconnecting happens on its own, with a 1 s -> 60 s pause.
// If that is not enough, the main loop escalates with logic/wifi_watchdog.h:
// wifi_kick() (a lost retry), wifi_restart_interface() (off/on), and finally a restart.
#pragma once

#include <cstdint>

void wifi_start(const char* ssid, const char* password, const char* hostname);
bool wifi_connected();
int wifi_rssi();                    // 0 if not connected
uint32_t wifi_disconnects();        // number of drops of a live link since boot
uint32_t wifi_failed_attempts();    // failed attempts + drops since boot
uint32_t wifi_interface_restarts(); // how many times the interface was switched off/on
int wifi_last_reason();             // reason of the last disconnect (0 = none yet)
uint32_t wifi_last_activity_s();    // uptime of the last attempt or disconnect

void wifi_kick();                   // start an attempt now (does nothing if connected)
void wifi_restart_interface();      // esp_wifi_stop() + esp_wifi_start()
