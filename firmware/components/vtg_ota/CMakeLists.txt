idf_component_register(
    SRCS "src/ota.cpp"
    INCLUDE_DIRS "include"
    REQUIRES
        esp_http_server app_update esp_partition esp_system log esp_netif lwip mbedtls
)
