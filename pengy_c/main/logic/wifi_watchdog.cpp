#include "logic/wifi_watchdog.h"

WifiAction WifiWatchdog::tick(uint32_t now_s, bool connected, uint32_t failed_attempts, uint32_t last_activity_s)
{
    if (connected) {
        down_ = false;
        return WifiAction::None;
    }
    if (!down_) {
        // Start of an outage (or boot): failures from before do not count.
        down_ = true;
        down_since_ = now_s;
        fails_base_ = failed_attempts;
    }
    if (now_s - down_since_ >= cfg_.reboot_after_s) {
        return WifiAction::Reboot;
    }
    if (failed_attempts - fails_base_ >= cfg_.fails_per_restart) {
        fails_base_ = failed_attempts;
        return WifiAction::RestartInterface;
    }
    if (now_s >= last_activity_s && now_s - last_activity_s >= cfg_.stall_s) {
        return WifiAction::Kick;
    }
    return WifiAction::None;
}
