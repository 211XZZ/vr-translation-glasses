#pragma once
// Transport abstraction: WebSocket (primary, bidirectional) and UDP
// (secondary/legacy).  Both feed the same NDJSON session layer.

#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <vector>

#include "esp_err.h"
#include "esp_websocket_client.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace vtg {

enum class RxKind { Text, Binary };

struct RxSource {
    uint32_t ipv4 = 0;             // network byte order; 0 for the WebSocket server
    std::function<void()> accept;  // adopt the sender as reply peer (UDP only)
};
// The session layer calls src.accept() only for messages that parsed.
using RxCallback = std::function<void(RxKind, const uint8_t*, size_t, const RxSource&)>;

class Transport {
public:
    virtual ~Transport() = default;
    virtual esp_err_t start(RxCallback cb) = 0;
    virtual esp_err_t send_text(std::string_view text) = 0;
    virtual esp_err_t send_binary(const uint8_t* data, size_t len) = 0;
    virtual bool connected() const = 0;
    virtual const char* name() const = 0;
};

class WsTransport final : public Transport {
public:
    explicit WsTransport(std::string uri);
    ~WsTransport() override;

    esp_err_t start(RxCallback cb) override;
    // Retarget to a new URI: stops the old client, re-inits with the new one.
    // Used to follow a phone that announced a different address ("advert").
    esp_err_t retarget(std::string uri);
    esp_err_t send_text(std::string_view text) override;
    esp_err_t send_binary(const uint8_t* data, size_t len) override;
    bool connected() const override { return up_.load(); }
    const char* name() const override { return "ws"; }
    const std::string& uri() const { return uri_; }

private:
    static void event_handler(void* arg, esp_event_base_t base, int32_t id, void* data);
    void on_event(esp_websocket_event_data_t* ev);
    esp_err_t open();

    std::string uri_;
    esp_websocket_client_handle_t client_ = nullptr;
    RxCallback cb_;
    std::atomic<bool> up_{false};
    int backoff_ms_ = 1000;
    std::string text_assembly_;
    std::vector<uint8_t> bin_assembly_;
    // Set when a frame overflowed; the rest of it is discarded.
    bool text_drop_ = false;
    bool bin_drop_ = false;
};

class UdpTransport final : public Transport {
public:
    explicit UdpTransport(uint16_t port);
    ~UdpTransport() override;

    esp_err_t start(RxCallback cb) override;
    esp_err_t send_text(std::string_view text) override;
    esp_err_t send_binary(const uint8_t* data, size_t len) override;
    bool connected() const override;
    const char* name() const override { return "udp"; }

private:
    static void task_entry(void* arg);
    void loop();
    void stop();

    uint16_t port_;
    int sock_ = -1;
    RxCallback cb_;
    TaskHandle_t task_ = nullptr;
    std::atomic<bool> running_{false};
    mutable std::mutex peer_mutex_;
    bool has_peer_ = false;
    uint32_t peer_addr_ = 0;
    uint16_t peer_port_ = 0;
    uint32_t peer_seen_ms_ = 0;
};

class TransportMux {
public:
    TransportMux(std::string ws_uri, uint16_t udp_port, bool enable_ws, bool enable_udp);
    esp_err_t start(RxCallback cb);
    // Follow the phone: swap the WebSocket target (no-op if unchanged).
    esp_err_t retarget_ws(std::string uri);
    esp_err_t send_text(std::string_view text);
    esp_err_t send_binary(const uint8_t* data, size_t len);
    bool ws_up() const;
    bool udp_peer() const;
    const char* active() const;
    const std::string& ws_uri() const;

private:
    std::unique_ptr<WsTransport> ws_;
    std::unique_ptr<UdpTransport> udp_;
};

}  // namespace vtg
