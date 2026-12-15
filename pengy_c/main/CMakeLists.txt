idf_component_register(
    SRCS
        "main.cpp"
        "app_config.cpp"
        "board.cpp"
        "clock.cpp"
        "commands.cpp"
        "diag.cpp"
        "led.cpp"
        "mqtt_link.cpp"
        "ota_update.cpp"
        "payloads.cpp"
        "sampler.cpp"
        "sensor_community.cpp"
        "sps30_probe.cpp"
        "wifi_link.cpp"
        "logic/aqi.cpp"
        "logic/average_window.cpp"
        "logic/minute_window.cpp"
        "logic/version.cpp"
        "logic/wifi_watchdog.cpp"
        "sensors/bme280.cpp"
        "sensors/i2c_bus.cpp"
        "sensors/sds011.cpp"
        "sensors/sen55.cpp"
        "sensors/sps30.cpp"
    INCLUDE_DIRS "."
    PRIV_REQUIRES
        app_update
        esp_app_format
        esp_driver_i2c
        esp_driver_rmt
        esp_driver_uart
        esp_event
        esp_http_client
        esp_https_ota
        esp_netif
        esp_partition
        esp_timer
        esp_wifi
        espcoredump
        json
        mbedtls
        mqtt
        nvs_flash
        spiffs
)

# Device configuration: if config/device/config.json exists, a SPIFFS
# image is built and "idf.py flash" writes it to the "storage" partition.
# OTA never changes this partition.
idf_build_get_property(project_dir PROJECT_DIR)
if(EXISTS "${project_dir}/config/device/config.json")
    spiffs_create_partition_image(storage "${project_dir}/config/device" FLASH_IN_PROJECT)
endif()
