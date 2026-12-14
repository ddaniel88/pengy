// Commands from <base>/<uid>/cmd/#, JSON of the form:
//   {"op":"ota","token":"...","request_id":"ota-001"}
//   {"op":"reboot","token":"..."}
//   {"op":"ping"}            -> the reply is a diag message with kind="ping"
//   {"op":"sps30_diag","token":"...","action":"observe","test_id":"t1","seq":1765280000}
//                            -> SPS30 diagnostics / service action (sps30_probe.h); the
//                               report arrives on diag. Same message as in MicroPython.
//
// "ota", "reboot" and "sps30_diag" require security.ota_token (in the MicroPython version
// reboot did not require a token); "sps30_diag" also requires security.ota_enabled, as in
// MicroPython. Retained commands are already ignored in mqtt_link. The sps30_diag seq
// (strictly increasing, stored in NVS) is checked in main.cpp, not here.
#pragma once

#include <string>

#include "app_config.h"
#include "sps30_probe.h"

enum class CommandOp {
    None,     // invalid, unknown or rejected command
    Ota,
    Reboot,
    Ping,
    Sps30Diag,
};

struct Command {
    CommandOp op = CommandOp::None;
    std::string request_id;  // only [A-Za-z0-9._:-], at most 40 characters
    std::string rejected;    // rejection reason, for the log
    Sps30Request sps30;      // only for Sps30Diag
};

Command command_parse(const char* json, const AppConfig& cfg);
