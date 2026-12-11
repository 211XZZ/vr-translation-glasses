#pragma once
// Persistent device configuration (NVS) with Kconfig defaults.

#include <cstdint>
#include <string>

#include "esp_err.h"
#include "nvs.h"

namespace vtg {

struct DeviceConfig {
    std::string wifi_ssid;
    std::string wifi_pass;
    // Second network (e.g. home vs office).  The Wi-Fi manager tries the
    // primary first and falls back to this one; empty = single-network mode.
    std::string wifi2_ssid;
    std::string wifi2_pass;
    std::string ws_uri;
    uint16_t udp_port = 4210;

    uint8_t brightness = 200;
    uint8_t max_lines = 3;
    bool show_source = false;
    uint32_t ttl_ms = 8000;
};

class ConfigStore {
public:
    esp_err_t init();
    DeviceConfig load() const;
    esp_err_t save(const DeviceConfig& cfg);
    esp_err_t erase();

    // Stable 12-hex-character ID derived from the WiFi STA MAC.
    const std::string& device_id() const { return device_id_; }

    // Provisioning helpers (single key writes).
    esp_err_t set_wifi(const std::string& ssid, const std::string& pass);
    esp_err_t set_wifi2(const std::string& ssid, const std::string& pass);
    esp_err_t set_ws_uri(const std::string& uri);

private:
    nvs_handle_t handle_ = 0;
    bool ready_ = false;
    std::string device_id_;
};

}  // namespace vtg
