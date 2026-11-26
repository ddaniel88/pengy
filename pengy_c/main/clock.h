// Real-time clock (UTC) via SNTP. Job scheduling does NOT use this clock
// (it uses the monotonic esp_timer); the real-time clock is used only for ts in messages
// and for minute/aggregate boundaries.
#pragma once

#include <cstdint>

void clock_start();       // after esp_netif_init(); NTP repeats on its own every 1 h
bool clock_is_set();      // false until the first NTP sync succeeds
int64_t clock_now();      // unix seconds (UTC)
bool clock_utc_hour(int& hour);

// Seconds since boot (monotonic, independent of NTP).
uint32_t uptime_s();
