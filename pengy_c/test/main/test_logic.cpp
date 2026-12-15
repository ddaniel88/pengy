// Unity tests for pure logic (no sensors or network).
#include <cmath>
#include <cstdio>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "logic/aqi.h"
#include "logic/average_window.h"
#include "logic/minute_window.h"
#include "logic/version.h"
#include "logic/wifi_watchdog.h"
#include "unity.h"

namespace {

MinuteWindow g_window;  // too large for the stack; static

Sample pm_sample(double pm25, double temp = NAN)
{
    Sample s;
    s.set(Field::Pm1, pm25 * 0.8);
    s.set(Field::Pm25, pm25);
    s.set(Field::Pm4, pm25 * 1.05);
    s.set(Field::Pm10, pm25 * 1.1);
    if (!std::isnan(temp)) {
        s.set(Field::Temperature, temp);
    }
    return s;
}

}  // namespace

// --- trimmed mean (same examples as in the Codex check of the MicroPython driver) ---

void test_trimmed_mean_constant()
{
    double v[10];
    for (double& x : v) {
        x = 5.0;
    }
    TEST_ASSERT_EQUAL_DOUBLE(5.0, trimmed_mean(v, 10, true));
}

void test_trimmed_mean_drops_one_outlier()
{
    double v[10];
    for (double& x : v) {
        x = 5.0;
    }
    v[3] = 100.0;
    TEST_ASSERT_EQUAL_DOUBLE(5.0, trimmed_mean(v, 10, true));
    TEST_ASSERT_EQUAL_DOUBLE(14.5, trimmed_mean(v, 10, false));
}

void test_trimmed_mean_two_values_not_trimmed()
{
    const double v[2] = {1.0, 3.0};
    TEST_ASSERT_EQUAL_DOUBLE(2.0, trimmed_mean(v, 2, true));
}

// --- PM rule ---

void test_pm_bounds()
{
    TEST_ASSERT_TRUE(pm_value_valid(0.0));
    TEST_ASSERT_TRUE(pm_value_valid(1000.0));
    TEST_ASSERT_FALSE(pm_value_valid(1000.01));
    TEST_ASSERT_FALSE(pm_value_valid(-0.1));
    TEST_ASSERT_FALSE(pm_value_valid(NAN));
    TEST_ASSERT_FALSE(pm_value_valid(INFINITY));
}

void test_minute_normal_average()
{
    g_window.reset();
    for (int i = 0; i < 20; ++i) {
        g_window.add(pm_sample(4.0, 21.0));
    }
    const Record r = g_window.close(true);
    TEST_ASSERT_EQUAL(20, r.count);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_TRUE(r.has_field(Field::Pm25));
    TEST_ASSERT_DOUBLE_WITHIN(1e-9, 4.0, r.get(Field::Pm25));
    TEST_ASSERT_DOUBLE_WITHIN(1e-9, 21.0, r.get(Field::Temperature));
    TEST_ASSERT_FALSE(r.has_field(Field::Humidity));
}

void test_minute_one_bad_pm_drops_whole_pm_group_keeps_meteo()
{
    g_window.reset();
    for (int i = 0; i < 19; ++i) {
        g_window.add(pm_sample(4.0, 21.0));
    }
    g_window.add(pm_sample(12000.0, 21.0));  // one sample out of range
    const Record r = g_window.close(true);
    TEST_ASSERT_TRUE(r.pm_rejected);
    TEST_ASSERT_FALSE(r.has_field(Field::Pm1));
    TEST_ASSERT_FALSE(r.has_field(Field::Pm25));
    TEST_ASSERT_FALSE(r.has_field(Field::Pm4));
    TEST_ASSERT_FALSE(r.has_field(Field::Pm10));
    TEST_ASSERT_TRUE(r.has_field(Field::Temperature));
    TEST_ASSERT_DOUBLE_WITHIN(1e-9, 21.0, r.get(Field::Temperature));
}

void test_minute_nan_pm_drops_pm_group()
{
    g_window.reset();
    g_window.add(pm_sample(4.0));
    Sample bad = pm_sample(4.0);
    bad.set(Field::Pm10, NAN);
    g_window.add(bad);
    const Record r = g_window.close(true);
    TEST_ASSERT_TRUE(r.pm_rejected);
    TEST_ASSERT_FALSE(r.has_pm());
}

void test_minute_zero_and_1000_are_valid()
{
    // Zero stays valid as long as not all of PM1, PM2.5 and PM10 are below 1.
    g_window.reset();
    for (int i = 0; i < 5; ++i) {
        Sample z = pm_sample(0.0);
        z.set(Field::Pm10, 1.0);
        g_window.add(z);
    }
    Record r = g_window.close(true);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_TRUE(r.has_field(Field::Pm25));
    TEST_ASSERT_EQUAL_DOUBLE(0.0, r.get(Field::Pm25));

    g_window.reset();
    Sample s;
    s.set(Field::Pm25, 1000.0);
    g_window.add(s);
    r = g_window.close(false);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_EQUAL_DOUBLE(1000.0, r.get(Field::Pm25));
}

Sample low_sample(double pm1, double pm25, double pm10, double temp = NAN)
{
    Sample s;
    s.set(Field::Pm1, pm1);
    s.set(Field::Pm25, pm25);
    s.set(Field::Pm4, pm25);
    s.set(Field::Pm10, pm10);
    if (!std::isnan(temp)) {
        s.set(Field::Temperature, temp);
    }
    return s;
}

void test_minute_all_three_below_one_drops_pm_group_keeps_meteo()
{
    g_window.reset();
    for (int i = 0; i < 19; ++i) {
        g_window.add(pm_sample(4.0, 21.0));
    }
    g_window.add(low_sample(0.2, 0.5, 0.99, 21.0));  // one sample with all three < 1
    const Record r = g_window.close(true);
    TEST_ASSERT_TRUE(r.pm_rejected);
    TEST_ASSERT_FALSE(r.has_pm());
    TEST_ASSERT_TRUE(r.has_field(Field::Temperature));
    TEST_ASSERT_DOUBLE_WITHIN(1e-9, 21.0, r.get(Field::Temperature));
}

void test_minute_all_three_zero_drops_pm_group()
{
    g_window.reset();
    g_window.add(low_sample(0.0, 0.0, 0.0));
    const Record r = g_window.close(true);
    TEST_ASSERT_TRUE(r.pm_rejected);
    TEST_ASSERT_FALSE(r.has_any());  // nothing valid: payload is not sent
}

void test_minute_exactly_one_or_above_keeps_pm()
{
    const Sample cases[] = {
        low_sample(1.0, 0.5, 0.5),
        low_sample(0.5, 1.0, 0.5),
        low_sample(0.5, 0.5, 1.0),
        low_sample(0.0, 0.0, 1.01),
        low_sample(0.0, 3.2, 0.0),
    };
    for (const Sample& s : cases) {
        g_window.reset();
        g_window.add(s);
        const Record r = g_window.close(false);
        TEST_ASSERT_FALSE(r.pm_rejected);
        TEST_ASSERT_TRUE(r.has_field(Field::Pm1));
        TEST_ASSERT_TRUE(r.has_field(Field::Pm25));
        TEST_ASSERT_TRUE(r.has_field(Field::Pm10));
    }
}

void test_minute_missing_channel_never_triggers_low_rule()
{
    // SDS011: only PM2.5 and PM10; PM1 is not invented.
    g_window.reset();
    Sample sds;
    sds.set(Field::Pm25, 0.0);
    sds.set(Field::Pm10, 0.0);
    g_window.add(sds);
    Record r = g_window.close(false);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_FALSE(r.has_field(Field::Pm1));
    TEST_ASSERT_EQUAL_DOUBLE(0.0, r.get(Field::Pm25));

    // No PM10 (e.g. a channel not read): the rule does not apply either.
    g_window.reset();
    Sample no10;
    no10.set(Field::Pm1, 0.2);
    no10.set(Field::Pm25, 0.2);
    no10.set(Field::Pm4, 0.2);
    g_window.add(no10);
    r = g_window.close(false);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_TRUE(r.has_field(Field::Pm25));
}

void test_minute_reset_clears_rejection()
{
    g_window.reset();
    g_window.add(pm_sample(5000.0));
    g_window.reset();
    g_window.add(pm_sample(3.0));
    const Record r = g_window.close(true);
    TEST_ASSERT_FALSE(r.pm_rejected);
    TEST_ASSERT_TRUE(r.has_field(Field::Pm25));
}

void test_minute_overflow_is_safe()
{
    g_window.reset();
    for (int i = 0; i < MinuteWindow::kMaxSamples + 20; ++i) {
        g_window.add(pm_sample(2.0));
    }
    const Record r = g_window.close(true);
    TEST_ASSERT_DOUBLE_WITHIN(1e-9, 2.0, r.get(Field::Pm25));
}

void test_minute_empty_sample_ignored()
{
    g_window.reset();
    g_window.add(Sample());
    TEST_ASSERT_EQUAL(0, g_window.samples());
    TEST_ASSERT_FALSE(g_window.close(true).has_any());
}

// --- multi-minute averages (aggregate, SC) ---

void test_average_per_field()
{
    AverageWindow w;
    w.reset();
    Record a;
    a.has[field_index(Field::Pm25)] = true;
    a.value[field_index(Field::Pm25)] = 10.0;
    a.has[field_index(Field::Temperature)] = true;
    a.value[field_index(Field::Temperature)] = 20.0;
    Record b;  // minute without PM (e.g. dropped under the PM rule)
    b.has[field_index(Field::Temperature)] = true;
    b.value[field_index(Field::Temperature)] = 22.0;
    w.add(a);
    w.add(b);
    const Record r = w.result();
    TEST_ASSERT_EQUAL(2, r.count);
    TEST_ASSERT_EQUAL_DOUBLE(10.0, r.get(Field::Pm25));
    TEST_ASSERT_EQUAL_DOUBLE(21.0, r.get(Field::Temperature));
    w.reset();
    TEST_ASSERT_TRUE(w.empty());
}

// --- versions ---

void test_version_format()
{
    TEST_ASSERT_TRUE(version_is_valid("2026-11-26_01"));
    TEST_ASSERT_FALSE(version_is_valid("2026-11-26-01"));
    TEST_ASSERT_FALSE(version_is_valid("2026-11-26_1"));
    TEST_ASSERT_FALSE(version_is_valid("test-ota-1"));
    TEST_ASSERT_FALSE(version_is_valid(nullptr));
}

void test_version_newer()
{
    TEST_ASSERT_TRUE(version_is_newer("2026-11-26_02", "2026-11-26_01"));
    TEST_ASSERT_TRUE(version_is_newer("2026-12-01_01", "2026-11-26_09"));
    TEST_ASSERT_FALSE(version_is_newer("2026-11-26_01", "2026-11-26_01"));
    TEST_ASSERT_FALSE(version_is_newer("2026-11-25_05", "2026-11-26_01"));
    TEST_ASSERT_FALSE(version_is_newer("bad", "2026-11-26_01"));
    // An invalid current version (a state like "test-ota-1" on Kowalski) does not block OTA
    TEST_ASSERT_TRUE(version_is_newer("2026-11-26_01", "test-ota-1"));
}

// --- AQI ---

void test_aqi_levels()
{
    Record r;
    TEST_ASSERT_EQUAL(-1, aqi_level(r));
    r.has[field_index(Field::Pm25)] = true;
    r.value[field_index(Field::Pm25)] = 10.0;
    TEST_ASSERT_EQUAL(0, aqi_level(r));
    r.value[field_index(Field::Pm25)] = 10.1;
    TEST_ASSERT_EQUAL(1, aqi_level(r));
    r.has[field_index(Field::Pm10)] = true;
    r.value[field_index(Field::Pm10)] = 151.0;  // the worse of the two determines the level
    TEST_ASSERT_EQUAL(5, aqi_level(r));
}

// From test_app.cpp
void test_config_legacy_format();
void test_config_missing_uid();
void test_config_invalid_json();
void test_config_out_of_range_ignored();
void test_command_ping_without_token();
void test_command_reboot_needs_token();
void test_command_ota_token_and_request_id();
void test_command_ota_disabled_or_no_token_configured();
void test_command_garbage();
void test_payload_minute_format();
void test_payload_minute_empty_not_sent();
void test_payload_agg_format();

// From test_sps30.cpp
void test_command_sps30_diag_parse();
void test_sps30_observe_reports_without_touching_sensor();
void test_sps30_clean_only_after_delivered_observe();
void test_sps30_reset_only_after_delivered_restart();
void test_sps30_rejected_frames_stay_in_raw_trace();
void test_sps30_cancel_timeout_and_failed_clean();

// --- Wi-Fi watchdog (escalation when Wi-Fi does not come back on its own) ---

void test_wifi_watchdog_connected_does_nothing()
{
    WifiWatchdog w;
    for (uint32_t t = 0; t < 2000; t += 10) {
        TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(t, true, 0, 0)));
    }
    TEST_ASSERT_EQUAL_UINT32(0, w.down_seconds(2000));
}

void test_wifi_watchdog_restarts_interface_after_five_failures()
{
    WifiWatchdog w;
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(100, true, 3, 100)));
    // outage starts at 4 failures (the drop itself); five more failed attempts -> restart
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(101, false, 4, 101)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(110, false, 7, 110)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(115, false, 8, 115)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::RestartInterface), static_cast<int>(w.tick(120, false, 9, 120)));
    // counting starts again: the next restart after five more
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(130, false, 13, 130)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::RestartInterface), static_cast<int>(w.tick(140, false, 14, 140)));
}

void test_wifi_watchdog_kicks_lost_retry()
{
    WifiWatchdog w;
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(10, false, 1, 10)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(99, false, 1, 10)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::Kick), static_cast<int>(w.tick(100, false, 1, 10)));
    // after the kick wifi_link reports new activity -> quiet again
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(101, false, 1, 100)));
    // activity time "from the future" (read between two clocks) is not a stall
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(102, false, 1, 103)));
}

void test_wifi_watchdog_reboots_after_ten_minutes()
{
    WifiWatchdog w;
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(1000, false, 0, 1000)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(1599, false, 0, 1590)));
    TEST_ASSERT_EQUAL_UINT32(599, w.down_seconds(1599));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::Reboot), static_cast<int>(w.tick(1600, false, 0, 1590)));
}

void test_wifi_watchdog_reconnect_resets_outage()
{
    WifiWatchdog w;
    w.tick(0, false, 0, 0);
    w.tick(500, false, 2, 500);
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(550, true, 2, 540)));
    // a new outage counts from its own start, not from the first one
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(560, false, 3, 560)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::None), static_cast<int>(w.tick(1159, false, 3, 1150)));
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::Reboot), static_cast<int>(w.tick(1160, false, 3, 1150)));
}

void test_wifi_watchdog_reboot_wins_over_other_actions()
{
    WifiWatchdogConfig c;
    c.reboot_after_s = 60;
    WifiWatchdog w(c);
    w.tick(0, false, 0, 0);
    TEST_ASSERT_EQUAL(static_cast<int>(WifiAction::Reboot), static_cast<int>(w.tick(200, false, 50, 0)));
}

extern "C" void app_main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_config_legacy_format);
    RUN_TEST(test_config_missing_uid);
    RUN_TEST(test_config_invalid_json);
    RUN_TEST(test_config_out_of_range_ignored);
    RUN_TEST(test_command_ping_without_token);
    RUN_TEST(test_command_reboot_needs_token);
    RUN_TEST(test_command_ota_token_and_request_id);
    RUN_TEST(test_command_ota_disabled_or_no_token_configured);
    RUN_TEST(test_command_garbage);
    RUN_TEST(test_payload_minute_format);
    RUN_TEST(test_payload_minute_empty_not_sent);
    RUN_TEST(test_payload_agg_format);
    RUN_TEST(test_command_sps30_diag_parse);
    RUN_TEST(test_sps30_observe_reports_without_touching_sensor);
    RUN_TEST(test_sps30_clean_only_after_delivered_observe);
    RUN_TEST(test_sps30_reset_only_after_delivered_restart);
    RUN_TEST(test_sps30_rejected_frames_stay_in_raw_trace);
    RUN_TEST(test_sps30_cancel_timeout_and_failed_clean);
    RUN_TEST(test_trimmed_mean_constant);
    RUN_TEST(test_trimmed_mean_drops_one_outlier);
    RUN_TEST(test_trimmed_mean_two_values_not_trimmed);
    RUN_TEST(test_pm_bounds);
    RUN_TEST(test_minute_normal_average);
    RUN_TEST(test_minute_one_bad_pm_drops_whole_pm_group_keeps_meteo);
    RUN_TEST(test_minute_nan_pm_drops_pm_group);
    RUN_TEST(test_minute_zero_and_1000_are_valid);
    RUN_TEST(test_minute_all_three_below_one_drops_pm_group_keeps_meteo);
    RUN_TEST(test_minute_all_three_zero_drops_pm_group);
    RUN_TEST(test_minute_exactly_one_or_above_keeps_pm);
    RUN_TEST(test_minute_missing_channel_never_triggers_low_rule);
    RUN_TEST(test_minute_reset_clears_rejection);
    RUN_TEST(test_minute_overflow_is_safe);
    RUN_TEST(test_minute_empty_sample_ignored);
    RUN_TEST(test_average_per_field);
    RUN_TEST(test_version_format);
    RUN_TEST(test_version_newer);
    RUN_TEST(test_aqi_levels);
    RUN_TEST(test_wifi_watchdog_connected_does_nothing);
    RUN_TEST(test_wifi_watchdog_restarts_interface_after_five_failures);
    RUN_TEST(test_wifi_watchdog_kicks_lost_retry);
    RUN_TEST(test_wifi_watchdog_reboots_after_ten_minutes);
    RUN_TEST(test_wifi_watchdog_reconnect_resets_outage);
    RUN_TEST(test_wifi_watchdog_reboot_wins_over_other_actions);
    const int failures = UNITY_END();
    std::printf("PENGY_TESTS_DONE failures=%d\n", failures);
    for (;;) {
        vTaskDelay(portMAX_DELAY);
    }
}
