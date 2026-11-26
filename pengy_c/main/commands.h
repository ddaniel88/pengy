// Commands from <base>/<uid>/cmd/#, JSON of the form:
//   {"op":"ota","token":"...","request_id":"ota-001"}
//   {"op":"reboot","token":"..."}
//   {"op":"ping"}            -> the reply is a diag message with kind="ping"
//
// "ota" and "reboot" require security.ota_token (in the MicroPython version reboot
// did not require a token). Retained commands are already ignored in mqtt_link.
#pragma once

#include <string>

#include "app_config.h"

enum class CommandOp {
    None,     // invalid, unknown or rejected command
    Ota,
    Reboot,
    Ping,
};

struct Command {
    CommandOp op = CommandOp::None;
    std::string request_id;  // only [A-Za-z0-9._:-], at most 40 characters
    std::string rejected;    // rejection reason, for the log
};

Command command_parse(const char* json, const AppConfig& cfg);
