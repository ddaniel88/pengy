#include "clock.h"

#include <ctime>

#include "esp_log.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"

namespace {
const char* TAG = "clock";
constexpr time_t kValidAfter = 1700000000;  // 2023-11-14; anything earlier means "clock not set"

void on_sync(struct timeval*)
{
    ESP_LOGI(TAG, "time synchronized");
}
}  // namespace

void clock_start()
{
    esp_sntp_config_t cfg = {};
    cfg.smooth_sync = false;
    cfg.server_from_dhcp = false;
    cfg.wait_for_sync = false;
    cfg.start = true;
    cfg.sync_cb = on_sync;
    cfg.num_of_servers = 3;
    cfg.servers[0] = "pool.ntp.org";
    cfg.servers[1] = "time.google.com";
    cfg.servers[2] = "time.cloudflare.com";
    esp_netif_sntp_init(&cfg);
}

bool clock_is_set()
{
    return time(nullptr) > kValidAfter;
}

int64_t clock_now()
{
    return static_cast<int64_t>(time(nullptr));
}

bool clock_utc_hour(int& hour)
{
    if (!clock_is_set()) {
        return false;
    }
    const time_t now = time(nullptr);
    struct tm utc;
    gmtime_r(&now, &utc);
    hour = utc.tm_hour;
    return true;
}

uint32_t uptime_s()
{
    return static_cast<uint32_t>(esp_timer_get_time() / 1000000);
}
