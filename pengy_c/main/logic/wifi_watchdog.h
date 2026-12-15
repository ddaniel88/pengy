// Escalation when Wi-Fi does not come back on its own (pure logic, tested in QEMU).
//
// wifi_link reconnects by itself with a 1 s -> 60 s pause. That is the normal path.
// This watchdog only steps in when that path is not enough:
//
//   1. kick:      no connect attempt and no disconnect event for stall_s seconds
//                 (a retry got lost) -> start a new attempt now.
//   2. interface: fails_per_restart failed attempts in a row -> switch the Wi-Fi
//                 interface off and on (like sta.active(False/True) in MicroPython).
//   3. reboot:    no Wi-Fi for reboot_after_s seconds -> restart the device.
//
// The counters come from wifi_link; the main loop calls tick() and carries out the action.
#pragma once

#include <cstdint>

enum class WifiAction { None, Kick, RestartInterface, Reboot };

struct WifiWatchdogConfig {
    uint32_t stall_s = 90;            // > max. retry pause (60 s) + one attempt
    uint32_t fails_per_restart = 5;   // as in MicroPython (wifi_fail_count >= 5)
    uint32_t reboot_after_s = 600;    // 10 min without Wi-Fi
};

class WifiWatchdog {
public:
    explicit WifiWatchdog(const WifiWatchdogConfig& cfg = WifiWatchdogConfig()) : cfg_(cfg) {}

    // now_s:           seconds since boot
    // connected:       Wi-Fi has an IP address
    // failed_attempts: failed attempts / disconnects since boot (only grows)
    // last_activity_s: when the last attempt started or the last disconnect arrived
    WifiAction tick(uint32_t now_s, bool connected, uint32_t failed_attempts, uint32_t last_activity_s);

    // Seconds without Wi-Fi (0 while connected).
    uint32_t down_seconds(uint32_t now_s) const { return down_ ? now_s - down_since_ : 0; }

private:
    WifiWatchdogConfig cfg_;
    bool down_ = false;
    uint32_t down_since_ = 0;
    uint32_t fails_base_ = 0;
};
