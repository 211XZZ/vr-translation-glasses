#include "transport.h"

#include <cstring>

#include "esp_log.h"

namespace vtg {
namespace {
constexpr const char* kTag = "ws";
}  // namespace

WsTransport::WsTransport(std::string uri) : uri_(std::move(uri)) {}

WsTransport::~WsTransport() {
    if (client_) {
        esp_websocket_client_stop(client_);
        esp_websocket_client_destroy(client_);
        client_ = nullptr;
    }
}

esp_err_t WsTransport::start(RxCallback cb) {
    if (uri_.empty()) return ESP_ERR_INVALID_ARG;
    cb_ = std::move(cb);
    esp_websocket_client_config_t cfg = {};
    cfg.uri = uri_.c_str();
    cfg.reconnect_timeout_ms = 3000;
    cfg.network_timeout_ms = 10000;
    cfg.buffer_size = 2048;
    cfg.disable_auto_reconnect = false;
    // Without this the client stops for good after a clean CLOSE frame (the
    // driver default), so a gracefully restarted server would never get the
    // glasses back without a power cycle.
    cfg.enable_close_reconnect = true;
    cfg.task_stack = 6144;

    client_ = esp_websocket_client_init(&cfg);
    if (!client_) {
        ESP_LOGE(kTag, "client init failed");
        return ESP_FAIL;
    }
    esp_websocket_register_events(client_, WEBSOCKET_EVENT_ANY, &WsTransport::event_handler, this);
    const esp_err_t err = esp_websocket_client_start(client_);
    if (err != ESP_OK) ESP_LOGE(kTag, "start failed: %s", esp_err_to_name(err));
    return err;
}

esp_err_t WsTransport::retarget(std::string uri) {
    if (uri.empty() || uri == uri_) return ESP_OK;
    if (!client_) {
        uri_ = std::move(uri);
        return ESP_OK;  // start() will pick the new URI up later
    }
    esp_websocket_client_stop(client_);
    esp_websocket_client_destroy(client_);
    client_ = nullptr;
    up_.store(false);
    text_assembly_.clear();
    bin_assembly_.clear();
    uri_ = std::move(uri);

    esp_websocket_client_config_t cfg = {};
    cfg.uri = uri_.c_str();
    cfg.reconnect_timeout_ms = 3000;
    cfg.network_timeout_ms = 10000;
    cfg.buffer_size = 2048;
    cfg.disable_auto_reconnect = false;
    cfg.enable_close_reconnect = true;
    cfg.task_stack = 6144;
    client_ = esp_websocket_client_init(&cfg);
    if (!client_) {
        ESP_LOGE(kTag, "re-init failed");
        return ESP_FAIL;
    }
    esp_websocket_register_events(client_, WEBSOCKET_EVENT_ANY, &WsTransport::event_handler, this);
    const esp_err_t err = esp_websocket_client_start(client_);
    if (err != ESP_OK) ESP_LOGE(kTag, "restart failed: %s", esp_err_to_name(err));
    ESP_LOGI(kTag, "retargeted to %s", uri_.c_str());
    return err;
}

esp_err_t WsTransport::send_text(std::string_view text) {
    if (!client_ || !connected()) return ESP_ERR_INVALID_STATE;
    const int n = esp_websocket_client_send_text(client_, text.data(), text.size(),
                                                 pdMS_TO_TICKS(1000));
    return n >= 0 ? ESP_OK : ESP_FAIL;
}

esp_err_t WsTransport::send_binary(const uint8_t* data, size_t len) {
    if (!client_ || !connected()) return ESP_ERR_INVALID_STATE;
    const int n = esp_websocket_client_send_bin(client_, reinterpret_cast<const char*>(data), len,
                                                pdMS_TO_TICKS(1000));
    return n >= 0 ? ESP_OK : ESP_FAIL;
}

void WsTransport::event_handler(void* arg, esp_event_base_t base, int32_t id, void* data) {
    (void)base;
    auto* self = static_cast<WsTransport*>(arg);
    if (!self) return;
    auto* ev = static_cast<esp_websocket_event_data_t*>(data);

    switch (id) {
        case WEBSOCKET_EVENT_CONNECTED:
            self->up_.store(true);
            ESP_LOGI(kTag, "connected to %s", self->uri_.c_str());
            break;
        case WEBSOCKET_EVENT_DISCONNECTED:
            self->up_.store(false);
            self->text_assembly_.clear();
            self->bin_assembly_.clear();
            ESP_LOGW(kTag, "disconnected");
            break;
        case WEBSOCKET_EVENT_CLOSED:
            // Clean close from the other side; the driver reconnects, but until
            // then we must not claim the link is up.
            self->up_.store(false);
            ESP_LOGW(kTag, "closed by peer");
            break;
        case WEBSOCKET_EVENT_ERROR:
            self->up_.store(false);
            ESP_LOGW(kTag, "transport error");
            break;
        case WEBSOCKET_EVENT_DATA:
            self->on_event(ev);
            break;
        default:
            break;
    }
}

void WsTransport::on_event(esp_websocket_event_data_t* ev) {
    if (!ev) return;

    if (ev->op_code == 0x01) {  // text
        if (ev->payload_offset == 0) text_assembly_.clear();
        if (ev->data_len > 0 && ev->data_ptr) {
            if (text_assembly_.size() + static_cast<size_t>(ev->data_len) <= 16384) {
                text_assembly_.append(ev->data_ptr, static_cast<size_t>(ev->data_len));
            } else {
                text_assembly_.clear();
                return;
            }
        }
        if (ev->payload_offset + ev->data_len >= ev->payload_len) {
            if (cb_ && !text_assembly_.empty()) {
                cb_(RxKind::Text, reinterpret_cast<const uint8_t*>(text_assembly_.data()),
                    text_assembly_.size(), RxSource{});
            }
            text_assembly_.clear();
        }
    } else if (ev->op_code == 0x02) {  // binary
        if (ev->payload_offset == 0) bin_assembly_.clear();
        if (ev->data_len > 0 && ev->data_ptr) {
            if (bin_assembly_.size() + static_cast<size_t>(ev->data_len) <= 65536) {
                bin_assembly_.insert(bin_assembly_.end(), ev->data_ptr,
                                     ev->data_ptr + ev->data_len);
            } else {
                bin_assembly_.clear();
                return;
            }
        }
        if (ev->payload_offset + ev->data_len >= ev->payload_len) {
            if (cb_ && !bin_assembly_.empty()) cb_(RxKind::Binary, bin_assembly_.data(), bin_assembly_.size(), RxSource{});
            bin_assembly_.clear();
        }
    } else if (ev->op_code == 0x08) {
        up_.store(false);
    }
}

}  // namespace vtg
