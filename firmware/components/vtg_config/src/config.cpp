#include "vtg/config.h"

#include <cstdio>
#include <cstring>

#include "esp_mac.h"
#include "sdkconfig.h"

namespace vtg {
namespace {

constexpr const char* kNamespace = "vtg";

std::string read_str(nvs_handle_t h, const char* key, const char* fallback) {
    char buf[192];
    size_t len = sizeof(buf);
    if (nvs_get_str(h, key, buf, &len) == ESP_OK) return std::string(buf, len > 0 ? len - 1 : 0);
    return fallback;
}

uint8_t read_u8(nvs_handle_t h, const char* key, uint8_t fallback) {
    uint8_t v = fallback;
    if (nvs_get_u8(h, key, &v) != ESP_OK) return fallback;
    return v;
}

uint32_t read_u32(nvs_handle_t h, const char* key, uint32_t fallback) {
    uint32_t v = fallback;
    if (nvs_get_u32(h, key, &v) != ESP_OK) return fallback;
    return v;
}

std::string make_device_id() {
    uint8_t mac[6] = {};
    if (esp_read_mac(mac, ESP_MAC_WIFI_STA) != ESP_OK) return "000000000000";
    char buf[13];
    std::snprintf(buf, sizeof(buf), "%02X%02X%02X%02X%02X%02X", mac[0], mac[1], mac[2], mac[3],
                  mac[4], mac[5]);
    return std::string(buf);
}

}  // namespace

esp_err_t ConfigStore::init() {
    device_id_ = make_device_id();
    esp_err_t err = nvs_open(kNamespace, NVS_READWRITE, &handle_);
    ready_ = (err == ESP_OK);
    return err;
}

DeviceConfig ConfigStore::load() const {
    DeviceConfig cfg;
    cfg.wifi_ssid = CONFIG_VTG_WIFI_SSID;
    cfg.wifi_pass = CONFIG_VTG_WIFI_PASSWORD;
    cfg.ws_uri = CONFIG_VTG_WS_URI;
    cfg.udp_port = CONFIG_VTG_UDP_PORT;
    cfg.brightness = CONFIG_VTG_BRIGHTNESS;
    cfg.max_lines = CONFIG_VTG_SUBTITLE_LINES;
#ifdef CONFIG_VTG_SHOW_SOURCE
    cfg.show_source = true;
#else
    cfg.show_source = false;
#endif
    cfg.ttl_ms = CONFIG_VTG_SUBTITLE_TTL_MS;

    if (!ready_) return cfg;
    cfg.wifi_ssid = read_str(handle_, "wifi_ssid", cfg.wifi_ssid.c_str());
    cfg.wifi_pass = read_str(handle_, "wifi_pass", cfg.wifi_pass.c_str());
    cfg.wifi2_ssid = read_str(handle_, "wifi2_ssid", cfg.wifi2_ssid.c_str());
    cfg.wifi2_pass = read_str(handle_, "wifi2_pass", cfg.wifi2_pass.c_str());
    cfg.ws_uri = read_str(handle_, "ws_uri", cfg.ws_uri.c_str());
    cfg.udp_port = static_cast<uint16_t>(read_u32(handle_, "udp_port", cfg.udp_port));
    cfg.brightness = read_u8(handle_, "brightness", cfg.brightness);
    cfg.max_lines = read_u8(handle_, "max_lines", cfg.max_lines);
    cfg.show_source = read_u8(handle_, "show_src", cfg.show_source ? 1 : 0) != 0;
    cfg.ttl_ms = read_u32(handle_, "ttl_ms", cfg.ttl_ms);
    return cfg;
}

esp_err_t ConfigStore::save(const DeviceConfig& cfg) {
    if (!ready_) return ESP_ERR_INVALID_STATE;
    esp_err_t err = nvs_set_str(handle_, "wifi_ssid", cfg.wifi_ssid.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "wifi_pass", cfg.wifi_pass.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "wifi2_ssid", cfg.wifi2_ssid.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "wifi2_pass", cfg.wifi2_pass.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "ws_uri", cfg.ws_uri.c_str());
    if (err == ESP_OK) err = nvs_set_u32(handle_, "udp_port", cfg.udp_port);
    if (err == ESP_OK) err = nvs_set_u8(handle_, "brightness", cfg.brightness);
    if (err == ESP_OK) err = nvs_set_u8(handle_, "max_lines", cfg.max_lines);
    if (err == ESP_OK) err = nvs_set_u8(handle_, "show_src", cfg.show_source ? 1 : 0);
    if (err == ESP_OK) err = nvs_set_u32(handle_, "ttl_ms", cfg.ttl_ms);
    if (err == ESP_OK) err = nvs_commit(handle_);
    return err;
}

esp_err_t ConfigStore::erase() {
    if (!ready_) return ESP_ERR_INVALID_STATE;
    esp_err_t err = nvs_erase_all(handle_);
    if (err == ESP_OK) err = nvs_commit(handle_);
    return err;
}

esp_err_t ConfigStore::set_wifi(const std::string& ssid, const std::string& pass) {
    if (!ready_) return ESP_ERR_INVALID_STATE;
    esp_err_t err = nvs_set_str(handle_, "wifi_ssid", ssid.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "wifi_pass", pass.c_str());
    if (err == ESP_OK) err = nvs_commit(handle_);
    return err;
}

esp_err_t ConfigStore::set_wifi2(const std::string& ssid, const std::string& pass) {
    if (!ready_) return ESP_ERR_INVALID_STATE;
    esp_err_t err = nvs_set_str(handle_, "wifi2_ssid", ssid.c_str());
    if (err == ESP_OK) err = nvs_set_str(handle_, "wifi2_pass", pass.c_str());
    if (err == ESP_OK) err = nvs_commit(handle_);
    return err;
}

esp_err_t ConfigStore::set_ws_uri(const std::string& uri) {
    if (!ready_) return ESP_ERR_INVALID_STATE;
    esp_err_t err = nvs_set_str(handle_, "ws_uri", uri.c_str());
    if (err == ESP_OK) err = nvs_commit(handle_);
    return err;
}

}  // namespace vtg
