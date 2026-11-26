// Tests for config, commands and MQTT message format (cJSON, no network).
#include <string>

#include "app_config.h"
#include "commands.h"
#include "payloads.h"
#include "unity.h"

namespace {

// Same shape as the real config.json of the MicroPython version (made-up values).
const char* kLegacyConfig = R"({
  "wifi": {"ssid": "mreza", "password": "lozinka"},
  "ota": {"channel": "latest", "latest_manifest_url": "https://example.invalid/old.json"},
  "mqtt_primary": {"enabled": true, "host": "broker.example", "port": 8883, "username": "u",
                   "password": "p", "tls": true, "connect_retries": 5, "socket_timeout": 5,
                   "base_topic": "pengy/rs/grad", "retain": true, "allow_ota_commands": true},
  "mqtt_secondary": {"enabled": true, "host": "test.mosquitto.org", "port": 1883, "tls": false,
                     "base_topic": "pengy/rs/grad"},
  "device": {"board": "esp32s3_n16r8", "uid": "pengy-wifi-test-0001", "lat": 43.0, "lon": 22.7,
             "sensors": ["sps30", "bme280"], "sds011_warmup_ms": 3000},
  "sampling": {"samples_per_min": 10, "trim": true, "agg_window": 10},
  "external": {"sensor_community": {"enabled": true, "sensor_id": "esp32-abc", "interval_seconds": 145,
                                    "software_version": "pengy-wifi-1.0", "retry_interval_seconds": 20,
                                    "sc_socket_timeout_s": 5, "retry_max": 2},
               "pengy_api": {"enabled": false}},
  "watchdog": {"enabled": true, "timeout_ms": 120000},
  "recovery": {"sensor_fail_threshold": 3, "periodic_diag_s": 600, "safe_mode_after_wdt_s": 300},
  "power": {"boot_quiet_s": 20},
  "security": {"admin_pin": "1234", "ota_enabled": true, "require_secure_ota": false, "ota_token": "tajna"},
  "led": {"night_dim_enabled": true, "night_start_hour_utc": 17, "night_end_hour_utc": 6,
          "night_brightness_percent": 10}
})";

AppConfig parsed_config()
{
    AppConfig c;
    std::string err;
    TEST_ASSERT_TRUE(config_parse(kLegacyConfig, c, err));
    return c;
}

}  // namespace

// --- config ---

void test_config_legacy_format()
{
    const AppConfig c = parsed_config();
    TEST_ASSERT_EQUAL_STRING("pengy-wifi-test-0001", c.uid.c_str());
    TEST_ASSERT_EQUAL_STRING("esp32s3_n16r8", c.board.c_str());
    TEST_ASSERT_EQUAL(2, static_cast<int>(c.sensors.size()));
    TEST_ASSERT_EQUAL_STRING("sps30", c.sensors[0].c_str());
    TEST_ASSERT_EQUAL_STRING("broker.example", c.mqtt_host.c_str());
    TEST_ASSERT_EQUAL(8883, c.mqtt_port);
    TEST_ASSERT_TRUE(c.mqtt_tls);
    TEST_ASSERT_TRUE(c.mqtt_retain);
    TEST_ASSERT_EQUAL_STRING("pengy/rs/grad", c.base_topic.c_str());
    TEST_ASSERT_TRUE(c.sc_enabled);
    TEST_ASSERT_EQUAL_STRING("esp32-abc", c.sc_sensor_id.c_str());
    TEST_ASSERT_EQUAL(145, c.sc_interval_s);
    TEST_ASSERT_FALSE(c.sc_pressure_pa);
    TEST_ASSERT_EQUAL_STRING("tajna", c.ota_token.c_str());
    TEST_ASSERT_TRUE(c.ota_manifest_url.empty());  // the old config has no C manifest
    TEST_ASSERT_EQUAL(10, c.agg_minutes);
    TEST_ASSERT_EQUAL(3, c.sample_interval_s);       // samples_per_min is ignored
    TEST_ASSERT_EQUAL(20, c.boot_quiet_s);
    TEST_ASSERT_EQUAL(600, c.periodic_diag_s);
    TEST_ASSERT_EQUAL(17, c.led_night_start_utc);
    TEST_ASSERT_EQUAL(10, c.led_night_percent);
}

void test_config_missing_uid()
{
    AppConfig c;
    std::string err;
    TEST_ASSERT_FALSE(config_parse(R"({"wifi":{"ssid":"x"},"mqtt_primary":{"host":"h","base_topic":"t"}})", c, err));
    TEST_ASSERT_EQUAL_STRING("device.uid missing", err.c_str());
}

void test_config_invalid_json()
{
    AppConfig c;
    std::string err;
    TEST_ASSERT_FALSE(config_parse("{not json", c, err));
}

void test_config_out_of_range_ignored()
{
    AppConfig c;
    std::string err;
    const char* json = R"({"wifi":{"ssid":"x"},"device":{"uid":"u"},
        "mqtt_primary":{"host":"h","base_topic":"t","port":0},
        "external":{"sensor_community":{"enabled":false,"interval_seconds":30}},
        "sampling":{"sample_interval_s":0}})";
    TEST_ASSERT_TRUE(config_parse(json, c, err));
    TEST_ASSERT_EQUAL(8883, c.mqtt_port);
    TEST_ASSERT_EQUAL(145, c.sc_interval_s);  // SC minimum is 145 s
    TEST_ASSERT_EQUAL(3, c.sample_interval_s);
}

// --- commands ---

void test_command_ping_without_token()
{
    const AppConfig c = parsed_config();
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::Ping), static_cast<int>(command_parse(R"({"op":"ping"})", c).op));
}

void test_command_reboot_needs_token()
{
    const AppConfig c = parsed_config();
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None), static_cast<int>(command_parse(R"({"op":"reboot"})", c).op));
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::Reboot),
                      static_cast<int>(command_parse(R"({"op":"reboot","token":"tajna"})", c).op));
}

void test_command_ota_token_and_request_id()
{
    const AppConfig c = parsed_config();
    const Command ok = command_parse(R"({"op":"ota","token":"tajna","request_id":"ota/../x y"})", c);
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::Ota), static_cast<int>(ok.op));
    TEST_ASSERT_EQUAL_STRING("ota..xy", ok.request_id.c_str());
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None),
                      static_cast<int>(command_parse(R"({"op":"ota","token":"pogresno"})", c).op));
}

void test_command_ota_disabled_or_no_token_configured()
{
    AppConfig c = parsed_config();
    c.ota_enabled = false;
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None),
                      static_cast<int>(command_parse(R"({"op":"ota","token":"tajna"})", c).op));
    c.ota_enabled = true;
    c.ota_token.clear();  // without a configured token there is no OTA or reboot
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None),
                      static_cast<int>(command_parse(R"({"op":"ota","token":""})", c).op));
}

void test_command_garbage()
{
    const AppConfig c = parsed_config();
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None), static_cast<int>(command_parse("xx", c).op));
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None), static_cast<int>(command_parse(R"({"op":"format"})", c).op));
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None), static_cast<int>(command_parse(R"([1,2])", c).op));
}

// --- message format ---

void test_payload_minute_format()
{
    Record r;
    r.ts = 1794004620;
    r.has[field_index(Field::Pm25)] = true;
    r.value[field_index(Field::Pm25)] = 4.6789;
    r.has[field_index(Field::Temperature)] = true;
    r.value[field_index(Field::Temperature)] = 21.004;
    TEST_ASSERT_EQUAL_STRING(R"({"device":"d","ts":1794004620,"data":{"pm2_5":4.68,"temperature":21}})",
                             payload_minute("d", r).c_str());
}

void test_payload_minute_empty_not_sent()
{
    Record r;
    r.ts = 1794004620;
    TEST_ASSERT_TRUE(payload_minute("d", r).empty());
}

void test_payload_agg_format()
{
    Record r;
    r.ts = 1794005200;
    r.count = 7;
    r.has[field_index(Field::Pressure)] = true;
    r.value[field_index(Field::Pressure)] = 1013.256;
    TEST_ASSERT_EQUAL_STRING(R"({"device":"d","ts":1794005200,"minutes":10,"count":7,"data":{"pressure":1013.26}})",
                             payload_agg("d", r, 10).c_str());
}
