// Unity tests for pure logic (no sensors or network).
#include <cmath>
#include <cstdio>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "logic/aqi.h"
#include "logic/average_window.h"
#include "logic/minute_window.h"
#include "logic/version.h"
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
    g_window.reset();
    for (int i = 0; i < 5; ++i) {
        g_window.add(pm_sample(0.0));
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
    RUN_TEST(test_trimmed_mean_constant);
    RUN_TEST(test_trimmed_mean_drops_one_outlier);
    RUN_TEST(test_trimmed_mean_two_values_not_trimmed);
    RUN_TEST(test_pm_bounds);
    RUN_TEST(test_minute_normal_average);
    RUN_TEST(test_minute_one_bad_pm_drops_whole_pm_group_keeps_meteo);
    RUN_TEST(test_minute_nan_pm_drops_pm_group);
    RUN_TEST(test_minute_zero_and_1000_are_valid);
    RUN_TEST(test_minute_reset_clears_rejection);
    RUN_TEST(test_minute_overflow_is_safe);
    RUN_TEST(test_minute_empty_sample_ignored);
    RUN_TEST(test_average_per_field);
    RUN_TEST(test_version_format);
    RUN_TEST(test_version_newer);
    RUN_TEST(test_aqi_levels);
    const int failures = UNITY_END();
    std::printf("PENGY_TESTS_DONE failures=%d\n", failures);
    for (;;) {
        vTaskDelay(portMAX_DELAY);
    }
}
