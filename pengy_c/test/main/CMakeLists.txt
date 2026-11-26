idf_component_register(
    SRCS
        "test_logic.cpp"
        "test_app.cpp"
        "../../main/app_config.cpp"
        "../../main/commands.cpp"
        "../../main/payloads.cpp"
        "../../main/logic/aqi.cpp"
        "../../main/logic/average_window.cpp"
        "../../main/logic/minute_window.cpp"
        "../../main/logic/version.cpp"
    INCLUDE_DIRS "." "../../main"
    REQUIRES unity json spiffs
)
