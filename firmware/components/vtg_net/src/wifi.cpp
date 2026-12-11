#include "wifi.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"

namespace vtg {
namespace {
constexpr const char* kTag = "wifi";
constexpr int kConnectedBit = BIT0;
constexpr uint32_t kBackoffMinMs = 1000;
constexpr uint32_t kBackoffMaxMs = 60000;
// Checked by the event handler before each retry; see wifi_pause_reconnect().
volatile bool g_reconnect_paused = false;
}  // namespace

void wifi_pause_reconnect(bool pause) { g_reconnect_paused = pause; }

esp_err_t WifiManager::init() {
    if (started_) return ESP_OK;
    events_ = xEventGroupCreate();
    if (!events_) return ESP_ERR_NO_MEM;

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK) return err;
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;

    esp_netif_t* netif = esp_netif_create_default_wifi_sta();
    if (!netif) return ESP_FAIL;
    netif_ = netif;

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&cfg);
    if (err != ESP_OK) return err;

    err = esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &WifiManager::event_handler,
                                              this, nullptr);
    if (err != ESP_OK) return err;
    err = esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                              &WifiManager::event_handler, this, nullptr);
    if (err != ESP_OK) return err;

    const esp_timer_create_args_t targs = {
        .callback = &WifiManager::retry_timer_cb,
        .arg = this,
        .dispatch_method = ESP_TIMER_TASK,
        .name = "wifi_retry",
        .skip_unhandled_events = true,
    };
    err = esp_timer_create(&targs, &retry_timer_);
    if (err != ESP_OK) return err;

    started_ = true;
    return ESP_OK;
}

esp_err_t WifiManager::connect(const std::string& ssid, const std::string& pass,
                               const std::string& ssid2, const std::string& pass2) {
    if (!started_) {
        esp_err_t err = init();
        if (err != ESP_OK) return err;
    }
    if (ssid.empty()) return ESP_ERR_INVALID_ARG;

    nets_[0] = {ssid, pass};
    nets_[1] = {ssid2, pass2};
    if (nets_[1].ssid == nets_[0].ssid) nets_[1] = {};  // dedupe: same SSID twice
    current_ = 0;
    failures_ = 0;
    active_ssid_ = nets_[0].ssid;

    wifi_config_t wc = {};
    std::strncpy(reinterpret_cast<char*>(wc.sta.ssid), nets_[0].ssid.c_str(),
                 sizeof(wc.sta.ssid) - 1);
    std::strncpy(reinterpret_cast<char*>(wc.sta.password), nets_[0].pass.c_str(),
                 sizeof(wc.sta.password) - 1);
    wc.sta.threshold.authmode =
        nets_[0].pass.empty() ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK;
    wc.sta.pmf_cfg.capable = true;

    esp_err_t err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err != ESP_OK) return err;
    err = esp_wifi_set_config(WIFI_IF_STA, &wc);
    if (err != ESP_OK) return err;

    // A wearable has no fan: modem sleep is mandatory for battery life.
    esp_wifi_set_ps(WIFI_PS_MIN_MODEM);

    err = esp_wifi_start();
    if (err != ESP_OK && err != ESP_ERR_WIFI_INIT_STATE) return err;
    return esp_wifi_connect();
}

void WifiManager::start_attempt() {
    if (nets_[current_].ssid.empty()) current_ = 0;
    const Net& net = nets_[current_];
    active_ssid_ = net.ssid;

    wifi_config_t wc = {};
    std::strncpy(reinterpret_cast<char*>(wc.sta.ssid), net.ssid.c_str(), sizeof(wc.sta.ssid) - 1);
    std::strncpy(reinterpret_cast<char*>(wc.sta.password), net.pass.c_str(),
                 sizeof(wc.sta.password) - 1);
    wc.sta.threshold.authmode = net.pass.empty() ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK;
    wc.sta.pmf_cfg.capable = true;
    esp_wifi_set_config(WIFI_IF_STA, &wc);
    esp_wifi_connect();
}

void WifiManager::retry_timer_cb(void* arg) {
    auto* self = static_cast<WifiManager*>(arg);
    if (g_reconnect_paused || self->connected_.load()) return;
    self->start_attempt();
}

void WifiManager::retry() {
    if (!started_ || connected_.load() || nets_[0].ssid.empty()) return;
    esp_timer_stop(retry_timer_);
    ESP_LOGI(kTag, "manual retry ssid=%s", nets_[current_].ssid.c_str());
    start_attempt();
}

bool WifiManager::same_subnet(uint32_t ipv4) const {
    if (!netif_ || ipv4 == 0) return false;
    esp_netif_ip_info_t info = {};
    if (esp_netif_get_ip_info(static_cast<esp_netif_t*>(netif_), &info) != ESP_OK) return false;
    if (info.ip.addr == 0 || info.netmask.addr == 0) return false;
    return ((ipv4 ^ info.ip.addr) & info.netmask.addr) == 0;
}

void WifiManager::event_handler(void* arg, esp_event_base_t base, int32_t id, void* data) {
    auto* self = static_cast<WifiManager*>(arg);
    if (!self) return;

    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        self->connected_ = false;
        if (self->events_) xEventGroupClearBits(self->events_, kConnectedBit);
        if (g_reconnect_paused) {
            // The fallback setup AP owns the radio right now: retrying here
            // would scan other channels and knock clients off the AP.
            ESP_LOGI(kTag, "disconnected (reconnect paused: setup AP active)");
            return;
        }
        // Multi-network rotation: after a few failures on one SSID, try the
        // other (e.g. left home -> try office).  A single configured network
        // just retries itself.
        const bool has_second = !self->nets_[1].ssid.empty();
        if (has_second && ++self->failures_ >= 3) {
            self->failures_ = 0;
            self->current_ = self->current_ == 0 ? 1 : 0;
            ESP_LOGW(kTag, "switching to ssid=%s", self->nets_[self->current_].ssid.c_str());
        }
        const uint32_t delay_ms = self->backoff_ms_;
        self->backoff_ms_ = std::min(delay_ms * 2, kBackoffMaxMs);
        ESP_LOGW(kTag, "disconnected, retrying ssid=%s in %u ms",
                 self->nets_[self->current_].ssid.c_str(), static_cast<unsigned>(delay_ms));
        esp_timer_stop(self->retry_timer_);
        esp_timer_start_once(self->retry_timer_, static_cast<uint64_t>(delay_ms) * 1000);
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const auto* ev = static_cast<const ip_event_got_ip_t*>(data);
        ESP_LOGI(kTag, "got ip " IPSTR " (ssid=%s)", IP2STR(&ev->ip_info.ip),
                 self->active_ssid_.c_str());
        self->connected_ = true;
        self->failures_ = 0;
        self->backoff_ms_ = kBackoffMinMs;
        esp_timer_stop(self->retry_timer_);
        if (self->events_) xEventGroupSetBits(self->events_, kConnectedBit);
    }
}

bool WifiManager::wait_connected(uint32_t timeout_ms) {
    if (!events_) return false;
    const EventBits_t bits = xEventGroupWaitBits(events_, kConnectedBit, pdFALSE, pdTRUE,
                                                 pdMS_TO_TICKS(timeout_ms));
    return (bits & kConnectedBit) != 0;
}

std::string WifiManager::ip() const {
    if (!netif_) return {};
    esp_netif_ip_info_t info = {};
    if (esp_netif_get_ip_info(static_cast<esp_netif_t*>(netif_), &info) != ESP_OK) return {};
    char buf[16];
    std::snprintf(buf, sizeof(buf), IPSTR, IP2STR(&info.ip));
    return buf;
}

int WifiManager::rssi() const {
    wifi_ap_record_t ap = {};
    if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) return ap.rssi;
    return 0;
}

}  // namespace vtg
