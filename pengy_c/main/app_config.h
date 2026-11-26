// Device configuration from config.json (SPIFFS partition "storage").
// The format is the same as in the MicroPython version; keys that are not
// used here (e.g. mqtt_secondary, ota.channel) are ignored.
#pragma once

#include <string>
#include <vector>

struct AppConfig {
    // wifi
    std::string wifi_ssid;
    std::string wifi_password;

    // device
    std::string uid;
    std::string board;
    std::vector<std::string> sensors;  // "sps30", "sen55", "bme280", "sds011"
    int bme280_address = 0x76;
    int i2c_sda = -1;      // -1 = from the board profile
    int i2c_scl = -1;
    int led_pin = -2;      // -2 = from the board profile, -1 = no LED
    bool sds011_duty = true;  // SDS011 runs 30 s per minute (preserves the laser)

    // mqtt_primary (the only broker)
    std::string mqtt_host;
    int mqtt_port = 8883;
    bool mqtt_tls = true;
    std::string mqtt_user;
    std::string mqtt_password;
    std::string base_topic;
    bool mqtt_retain = false;
    int mqtt_keepalive_s = 60;

    // sampling
    int sample_interval_s = 3;
    bool trim = true;
    int agg_minutes = 10;
    int min_samples_per_minute = 3;

    // external.sensor_community
    bool sc_enabled = false;
    std::string sc_url = "https://api.sensor.community/v1/push-sensor-data/";
    std::string sc_sensor_id;
    std::string sc_software_version = "pengy-wifi-1.0";
    int sc_interval_s = 145;
    int sc_timeout_s = 5;
    bool sc_pressure_pa = false;  // false = sends hPa like the MicroPython version

    // security + ota
    bool ota_enabled = true;
    std::string ota_token;
    std::string ota_manifest_url;  // may contain {chip}

    // recovery / power
    int periodic_diag_s = 600;
    int no_publish_reboot_min = 30;
    int boot_quiet_s = 20;

    // led
    bool led_night_dim = true;
    int led_night_start_utc = 17;
    int led_night_end_utc = 6;
    int led_night_percent = 10;
};

// Mounts SPIFFS and reads /cfg/config.json. Returns false and an error description.
bool config_load(AppConfig& out, std::string& error);

// Parsing and required-field validation only (also used in tests).
bool config_parse(const char* json, AppConfig& out, std::string& error);
