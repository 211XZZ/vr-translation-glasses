#pragma once
// Wi-Fi STA lifecycle.  Automatic reconnect is handled by the IDF driver;
// this class only tracks state and exposes a blocking wait for bring-up.

#include <string>

#include "esp_err.h"
#include "esp_event.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"

namespace vtg {

// Stop/resume the automatic STA reconnect loop.  While the fallback setup AP
// is up, every esp_wifi_connect() retry internally scans and hijacks the AP
// channel, which makes the AP drop clients mid-session (phones show the
// network as "unavailable").  The fallback AP pauses reconnects; closing it
// resumes them.
void wifi_pause_reconnect(bool pause);

class WifiManager {
public:
    esp_err_t init();
    // Primary network; optional second network for multi-environment use
    // (home / office).  When the primary cannot be found or joined, the
    // manager alternates attempts between the two.
    esp_err_t connect(const std::string& ssid, const std::string& pass,
                      const std::string& ssid2 = {}, const std::string& pass2 = {});
    bool wait_connected(uint32_t timeout_ms);
    bool connected() const { return connected_; }
    std::string ip() const;
    int rssi() const;
    // SSID the driver is currently trying / joined to.
    std::string active_ssid() const { return active_ssid_; }

private:
    static void event_handler(void* arg, esp_event_base_t base, int32_t id, void* data);
    void start_attempt();

    EventGroupHandle_t events_ = nullptr;
    void* netif_ = nullptr;
    bool started_ = false;
    volatile bool connected_ = false;

    struct Net {
        std::string ssid;
        std::string pass;
    };
    Net nets_[2];
    int current_ = 0;         // index into nets_ for the next attempt
    int failures_ = 0;        // consecutive failed attempts on current_
    std::string active_ssid_;
};

}  // namespace vtg
