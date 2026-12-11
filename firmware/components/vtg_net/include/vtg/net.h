#pragma once
// Network service: Wi-Fi + WebSocket/UDP transports + protocol session.
//
// Threading: on_message is invoked from the transport task.  Callers must
// bounce it onto their own queue (the app does this) and must not block.

#include <atomic>
#include <functional>
#include <memory>
#include <mutex>
#include <string>

#include "esp_err.h"
#include "vtg/config.h"
#include "vtg/protocol.h"

namespace vtg {

class WifiManager;
class TransportMux;

struct NetStats {
    bool wifi = false;
    bool ws = false;
    bool udp = false;
    int rssi = 0;
    std::string ip;
    uint32_t rx = 0;
    uint32_t tx = 0;
};

struct NetEvents {
    std::function<void(const Message&)> on_message;
    std::function<void()> on_link_change;
};

class NetService {
public:
    NetService(ConfigStore& store, DeviceConfig cfg);
    ~NetService();

    // Non-blocking.  Returns ESP_ERR_INVALID_ARG when no Wi-Fi credentials are
    // configured (the caller should start provisioning instead).
    esp_err_t start(NetEvents events);

    void tick(int battery_percent);

    esp_err_t send(const Message& msg);
    esp_err_t send_binary(const uint8_t* data, size_t len);

    NetStats stats() const;
    bool wifi_up() const;

private:
    static void task_entry(void* arg);
    void run();
    bool on_rx(bool binary, const uint8_t* data, size_t len);
    void handle(const Message& msg);
    void send_hello();
    void heartbeat();

    ConfigStore& store_;
    DeviceConfig cfg_;
    NetEvents events_;
    std::unique_ptr<WifiManager> wifi_;
    std::unique_ptr<TransportMux> mux_;
    std::atomic<int> battery_{-1};
    std::atomic<uint32_t> rx_count_{0};
    std::atomic<uint32_t> tx_count_{0};
    std::atomic<bool> running_{false};
    // Advert URI stashed by the rx task, consumed by the net task loop.
    // Guarded by the atomic handoff pattern: only the rx task writes a full
    // value, the net task clears it after taking a copy.
    std::string pending_ws_uri_;
    std::mutex pending_mutex_;
};

}  // namespace vtg
