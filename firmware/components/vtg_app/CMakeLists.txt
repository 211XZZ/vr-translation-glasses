idf_component_register(
    SRCS "src/app.cpp" "src/button.cpp"
    INCLUDE_DIRS "include"
    REQUIRES
        vtg_core vtg_font vtg_board vtg_config vtg_display vtg_net vtg_audio vtg_power vtg_ota
        nvs_flash esp_driver_gpio esp_pm
)
