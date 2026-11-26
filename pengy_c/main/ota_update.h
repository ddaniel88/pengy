// Full firmware image OTA.
//
// Flow: "ota" command -> download manifest (HTTPS, certificate check) ->
// check device/chip/version -> download .bin into the other OTA slot -> check
// size, version from the image and SHA-256 -> set for boot -> restart.
//
// Trial boot: the new version is "pending verify". It is confirmed only once
// the broker acknowledges the boot diag message and 30 s have passed. If that
// does not happen within 10 min, the firmware marks itself invalid and reboots;
// if the device crashes/hangs before confirmation, it is simply reset. In both
// cases the bootloader then starts the previous version.
#pragma once

#include <cstdint>
#include <string>

// Called once at startup; determines whether this is a trial boot.
void ota_init();
bool ota_trial_pending();

// Called from the main loop. healthy = MQTT works (boot diag acknowledged).
void ota_trial_tick(bool healthy, uint32_t uptime_s);

// Handles the OTA command. Starts OTA in a separate task or immediately reports
// "rejected" on ota_status (already running, trial boot, no manifest URL).
// In manifest_url_template, "{chip}" is replaced with esp32s3 / esp32.
void ota_request(const std::string& manifest_url_template, const std::string& request_id);
bool ota_running();
uint32_t ota_running_seconds();

// "valid", "pending_verify", "new", "invalid", "aborted", "undefined"
const char* ota_app_state();
