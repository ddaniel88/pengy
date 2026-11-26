// Diagnostic messages on <base>/<uid>/diag.
//
// boot:     reset reason (brownout is distinguished from power-on), version,
//           partition, OTA state, memory and a core dump summary if the
//           previous run ended in a crash.
// periodic: memory, RSSI, disconnect/dropped-message counters, sensors, SC.
#pragma once

#include <string>

#include "app_config.h"

void diag_init();  // once at startup: reset reason + core dump check

// Return JSON (empty string on failure).
std::string diag_boot_json(const AppConfig& cfg);
std::string diag_periodic_json(const AppConfig& cfg, const char* kind);

// Called when the broker acknowledges the boot message: erases the core dump from flash.
void diag_boot_delivered();
