idf_component_register(
    SRCS
        "src/wifi.cpp"
        "src/ws_transport.cpp"
        "src/udp_transport.cpp"
        "src/net_service.cpp"
        "src/provisioning.cpp"
    INCLUDE_DIRS "include"
    REQUIRES
        vtg_core vtg_config vtg_ota
        esp_wifi esp_netif esp_event esp_timer esp_http_server
        lwip nvs_flash
)
