idf_component_register(
    SRCS "src/audio_capture.cpp"
    INCLUDE_DIRS "include"
    REQUIRES vtg_core vtg_board esp_driver_i2s esp_timer
)
