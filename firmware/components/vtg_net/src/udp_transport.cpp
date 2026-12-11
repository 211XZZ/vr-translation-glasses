#include "transport.h"

#include <cerrno>
#include <cstring>

#include "esp_log.h"
#include "esp_timer.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"

namespace vtg {
namespace {
constexpr const char* kTag = "udp";
constexpr uint32_t kPeerTimeoutMs = 30000;

uint32_t now_ms() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }
}  // namespace

UdpTransport::UdpTransport(uint16_t port) : port_(port) {}

UdpTransport::~UdpTransport() { stop(); }

esp_err_t UdpTransport::start(RxCallback cb) {
    if (sock_ >= 0) return ESP_OK;
    cb_ = std::move(cb);

    sock_ = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock_ < 0) {
        ESP_LOGE(kTag, "socket failed: %d", errno);
        return ESP_FAIL;
    }

    int yes = 1;
    setsockopt(sock_, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    int rcvbuf = 16 * 1024;
    setsockopt(sock_, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof(rcvbuf));
    struct timeval tv = {};
    tv.tv_usec = 200000;
    setsockopt(sock_, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    sockaddr_in addr = {};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(port_);
    if (bind(sock_, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
        ESP_LOGE(kTag, "bind :%u failed: %d", port_, errno);
        close(sock_);
        sock_ = -1;
        return ESP_FAIL;
    }

    running_.store(true);
    if (xTaskCreate(&UdpTransport::task_entry, "udp_rx", 6144, this, 4, &task_) != pdPASS) {
        stop();
        return ESP_ERR_NO_MEM;
    }
    ESP_LOGI(kTag, "listening on :%u", port_);
    return ESP_OK;
}

void UdpTransport::stop() {
    running_.store(false);
    if (task_) {
        vTaskDelay(pdMS_TO_TICKS(250));
        task_ = nullptr;
    }
    if (sock_ >= 0) {
        close(sock_);
        sock_ = -1;
    }
}

void UdpTransport::task_entry(void* arg) {
    static_cast<UdpTransport*>(arg)->loop();
    vTaskDelete(nullptr);
}

void UdpTransport::loop() {
    uint8_t buf[1500];
    sockaddr_in src = {};
    RxSource source;
    source.accept = [this, &src] {
        std::lock_guard<std::mutex> lock(peer_mutex_);
        peer_addr_ = src.sin_addr.s_addr;
        peer_port_ = ntohs(src.sin_port);
        peer_seen_ms_ = now_ms();
        has_peer_ = true;
    };
    while (running_.load()) {
        src = {};
        socklen_t slen = sizeof(src);
        const int n = recvfrom(sock_, buf, sizeof(buf) - 1, 0,
                               reinterpret_cast<sockaddr*>(&src), &slen);
        if (n <= 0) continue;
        buf[n] = 0;

        source.ipv4 = src.sin_addr.s_addr;
        if (cb_) cb_(RxKind::Text, buf, static_cast<size_t>(n), source);
    }
}

bool UdpTransport::connected() const {
    std::lock_guard<std::mutex> lock(peer_mutex_);
    return has_peer_ && (now_ms() - peer_seen_ms_) < kPeerTimeoutMs;
}

esp_err_t UdpTransport::send_text(std::string_view text) {
    if (sock_ < 0) return ESP_ERR_INVALID_STATE;

    sockaddr_in dst = {};
    dst.sin_family = AF_INET;
    {
        std::lock_guard<std::mutex> lock(peer_mutex_);
        if (!has_peer_ || (now_ms() - peer_seen_ms_) >= kPeerTimeoutMs) {
            return ESP_ERR_INVALID_STATE;
        }
        dst.sin_addr.s_addr = peer_addr_;
        dst.sin_port = htons(peer_port_);
    }
    const int n = sendto(sock_, text.data(), text.size(), 0,
                         reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
    return n == static_cast<int>(text.size()) ? ESP_OK : ESP_FAIL;
}

esp_err_t UdpTransport::send_binary(const uint8_t* data, size_t len) {
    (void)data;
    (void)len;
    return ESP_ERR_NOT_SUPPORTED;
}

TransportMux::TransportMux(std::string ws_uri, uint16_t udp_port, bool enable_ws,
                           bool enable_udp) {
    if (enable_ws) ws_ = std::make_unique<WsTransport>(std::move(ws_uri));
    if (enable_udp) udp_ = std::make_unique<UdpTransport>(udp_port);
}

esp_err_t TransportMux::start(RxCallback cb) {
    esp_err_t err = ESP_ERR_INVALID_STATE;
    if (ws_) err = ws_->start(cb);
    if (udp_) {
        const esp_err_t e = udp_->start(cb);
        if (e == ESP_OK) err = ESP_OK;
    }
    return err;
}

esp_err_t TransportMux::send_text(std::string_view text) {
    if (ws_ && ws_->connected()) return ws_->send_text(text);
    if (udp_) return udp_->send_text(text);
    return ESP_ERR_INVALID_STATE;
}

esp_err_t TransportMux::send_binary(const uint8_t* data, size_t len) {
    if (ws_ && ws_->connected()) return ws_->send_binary(data, len);
    return ESP_ERR_NOT_SUPPORTED;
}

bool TransportMux::ws_up() const { return ws_ && ws_->connected(); }
bool TransportMux::udp_peer() const { return udp_ && udp_->connected(); }

esp_err_t TransportMux::retarget_ws(std::string uri) {
    if (!ws_) return ESP_ERR_INVALID_STATE;
    return ws_->retarget(std::move(uri));
}

const std::string& TransportMux::ws_uri() const {
    static const std::string kEmpty;
    return ws_ ? ws_->uri() : kEmpty;
}

const char* TransportMux::active() const {
    if (ws_up()) return "ws";
    if (udp_peer()) return "udp";
    return "none";
}

}  // namespace vtg
