// Diagnostic messages on <base>/<uid>/diag.
//
// boot:     reset reason (brownout is distinguished from power-on), restart_by after
//           a deliberate restart (diag_restart), version,
//           partition, OTA state, memory and a core dump summary if the
//           previous run ended in a crash.
// periodic: memory, RSSI, Wi-Fi/MQTT counters (incl. last Wi-Fi reason), sensors, SC.
#pragma once

#include <string>

#include "app_config.h"

void diag_init();  // once at startup: reset reason + core dump check

// Return JSON (empty string on failure).
std::string diag_boot_json(const AppConfig& cfg);
std::string diag_periodic_json(const AppConfig& cfg, const char* kind);

// Restart on purpose. The reason (max. 23 characters, e.g. "wifi_watchdog") is
// reported once as "restart_by" in the boot diag after the restart.
[[noreturn]] void diag_restart(const char* why);

// Called when the broker acknowledges the boot message: erases the core dump from flash.
void diag_boot_delivered();
