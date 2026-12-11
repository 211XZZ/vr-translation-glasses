#include "vtg/net.h"

#include <cstring>

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"
#include "transport.h"
#include "vtg/version.h"
#include "wifi.h"

namespace vtg {
namespace {
constexpr const char* kTag = "net";
constexpr uint32_t kHeartbeatMs = 10000;

uint32_t now_ms() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }
}  // namespace

NetService::NetService(ConfigStore& store, DeviceConfig cfg)
    : store_(store), cfg_(std::move(cfg)) {}

NetService::~NetService() = default;

esp_err_t NetService::start(NetEvents events) {
    if (cfg_.wifi_ssid.empty()) {
        ESP_LOGW(kTag, "no wifi credentials");
        return ESP_ERR_INVALID_ARG;
    }
    events_ = std::move(events);

    mux_ = std::make_unique<TransportMux>(cfg_.ws_uri, cfg_.udp_port,
                                          CONFIG_VTG_WS_ENABLED != 0,
                                          CONFIG_VTG_UDP_ENABLED != 0);
    wifi_ = std::make_unique<WifiManager>();
    esp_err_t err = wifi_->init();
    if (err != ESP_OK) return err;

    running_.store(true);
    if (xTaskCreate(&NetService::task_entry, "net", 8192, this, 5, nullptr) != pdPASS) {
        running_.store(false);
        return ESP_ERR_NO_MEM;
    }
    return ESP_OK;
}

void NetService::task_entry(void* arg) {
    static_cast<NetService*>(arg)->run();
    vTaskDelete(nullptr);
}

void NetService::run() {
    ESP_LOGI(kTag, "connecting to ssid=%s", cfg_.wifi_ssid.c_str());
    if (wifi_->connect(cfg_.wifi_ssid, cfg_.wifi_pass, cfg_.wifi2_ssid, cfg_.wifi2_pass) !=
        ESP_OK) {
        ESP_LOGE(kTag, "wifi connect call failed");
    }
    if (!wifi_->wait_connected(20000)) {
        ESP_LOGW(kTag, "wifi not up after 20s; transports will keep retrying");
    }

    const esp_err_t err =
        mux_->start([this](RxKind kind, const uint8_t* data, size_t len, const RxSource& src) {
            if (on_rx(kind == RxKind::Binary, data, len) && src.accept) src.accept();
        });
    if (err != ESP_OK) ESP_LOGW(kTag, "transport start: %s", esp_err_to_name(err));

    bool prev_ws = false;
    uint32_t last_hb = now_ms();
    while (running_.load()) {
        const bool ws = mux_->ws_up();
        if (ws && !prev_ws) {
            ESP_LOGI(kTag, "link up (%s)", mux_->active());
            send_hello();
            if (events_.on_link_change) events_.on_link_change();
        } else if (!ws && prev_ws) {
            ESP_LOGW(kTag, "link down");
            if (events_.on_link_change) events_.on_link_change();
        }
        prev_ws = ws;

        // Follow a phone that announced a new server address ("advert").
        // Deferred from the rx task: retargeting tears down and rebuilds the
        // WebSocket client, which needs the fat net-task stack.
        if (!pending_ws_uri_.empty()) {
            std::string uri;
            {
                std::lock_guard<std::mutex> lock(pending_mutex_);
                uri = pending_ws_uri_;
                pending_ws_uri_.clear();
            }
            if (!ws && uri != mux_->ws_uri()) {
                ESP_LOGI(kTag, "advert: following phone at %s", uri.c_str());
                if (mux_->retarget_ws(uri) == ESP_OK) {
                    cfg_.ws_uri = uri;
                    store_.set_ws_uri(uri);  // survives reboot; benign if NVS fails
                }
            }
        }

        const uint32_t now = now_ms();
        if (now - last_hb >= kHeartbeatMs) {
            last_hb = now;
            heartbeat();
        }
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

bool NetService::on_rx(bool binary, const uint8_t* data, size_t len) {
    if (binary) {
        // Audio uplink is only relevant in glasses-mic mode; the reference
        // phone-side implementation ignores it.  Kept for future use.
        return false;
    }
    if (!data || len == 0) return false;

    Message msg;
    std::string err;
    const std::string_view line(reinterpret_cast<const char*>(data), len);
    if (!decode_message(line, msg, &err)) {
        ESP_LOGW(kTag, "bad message: %s", err.c_str());
        return false;
    }
    ++rx_count_;

    if (msg.type == MsgType::Ping) {
        Message pong;
        pong.type = MsgType::Pong;
        pong.ts = msg.ts;
        send(pong);
        return true;
    }
    if (msg.type == MsgType::Hello) {
        Message ack;
        ack.type = MsgType::HelloAck;
        ack.seq = msg.seq;
        send(ack);
        send_hello();
        return true;
    }
    if (msg.type == MsgType::Advert) {
        // A phone on this network announced its WebSocket URI.  Only follow
        // it while the primary link is down (never fight an active server),
        // and only if it is actually different from what we dial now.
        // NOTE: this callback runs in the transport rx task with a small
        // stack; retargeting (stop/destroy/init of the WS client) is far too
        // heavy for it and overflowed udp_rx.  Defer to the net task loop,
        // which picks the request up within 500 ms.
        {
            std::lock_guard<std::mutex> lock(pending_mutex_);
            pending_ws_uri_ = msg.uri;
        }
        return true;
    }
    handle(msg);
    return true;
}

void NetService::handle(const Message& msg) {
    if (events_.on_message) events_.on_message(msg);
}

void NetService::tick(int battery_percent) { battery_.store(battery_percent); }

esp_err_t NetService::send(const Message& msg) {
    if (!mux_) return ESP_ERR_INVALID_STATE;
    const std::string line = encode_message(msg);
    const esp_err_t err = mux_->send_text(line);
    if (err == ESP_OK) ++tx_count_;
    return err;
}

esp_err_t NetService::send_binary(const uint8_t* data, size_t len) {
    if (!mux_) return ESP_ERR_INVALID_STATE;
    return mux_->send_binary(data, len);
}

void NetService::send_hello() {
    Message hello;
    hello.type = MsgType::Hello;
    hello.device_id = store_.device_id();
    hello.firmware = VTG_FW_VERSION;
    hello.model = "Verta HUD";
    send(hello);
}

void NetService::heartbeat() {
    const int rssi = wifi_ ? wifi_->rssi() : 0;
    Message status;
    status.type = MsgType::Status;
    status.battery = battery_.load();
    status.rssi = rssi;
    status.firmware = VTG_FW_VERSION;
    status.model = "Verta HUD";
    send(status);

    Message ping;
    ping.type = MsgType::Ping;
    ping.ts = now_ms();
    send(ping);
}

NetStats NetService::stats() const {
    NetStats s;
    s.wifi = wifi_ && wifi_->connected();
    s.ws = mux_ && mux_->ws_up();
    s.udp = mux_ && mux_->udp_peer();
    s.rssi = wifi_ ? wifi_->rssi() : 0;
    s.ip = wifi_ ? wifi_->ip() : "";
    s.rx = rx_count_.load();
    s.tx = tx_count_.load();
    return s;
}

bool NetService::wifi_up() const { return wifi_ && wifi_->connected(); }

}  // namespace vtg
