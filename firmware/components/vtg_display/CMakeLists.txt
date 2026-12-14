idf_component_register(
    SRCS
        "src/ssd1306.cpp"
        "src/bridge_display.cpp"
        "src/display_factory.cpp"
        "src/subtitle_renderer.cpp"
        "src/idle_anim.cpp"
        "src/xmas_tree_anim.cpp"
    INCLUDE_DIRS "include"
    REQUIRES vtg_core vtg_font vtg_board esp_driver_i2c esp_driver_uart esp_driver_gpio
)
