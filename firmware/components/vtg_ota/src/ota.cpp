#include "vtg/ota.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "esp_log.h"
#include "esp_netif.h"
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "mbedtls/sha256.h"
#include "sdkconfig.h"

namespace vtg {
namespace {

constexpr const char* kTag = "ota";
constexpr size_t kChunk = 4096;
constexpr size_t kMaxImage = 0x300000;  // ota_0/ota_1 partition size
constexpr int kMaxRecvTimeouts = 3;

httpd_handle_t g_server = nullptr;
std::string g_pin;

void reboot_task(void*) {
    vTaskDelay(pdMS_TO_TICKS(800));
    esp_restart();
}

esp_err_t fail(httpd_req_t* req, const char* status, const char* msg) {
    ESP_LOGE(kTag, "%s", msg);
    httpd_resp_set_status(req, status);
    return httpd_resp_sendstr(req, msg);
}

// IPv4 address of either end of the request socket.  The server listens on an
// IPv6 socket when lwIP has IPv6, so IPv4 peers show up as ::ffff:a.b.c.d.
bool sock_ipv4(int fd, bool peer, uint32_t& out) {
    sockaddr_storage ss = {};
    socklen_t len = sizeof(ss);
    const int r = peer ? getpeername(fd, reinterpret_cast<sockaddr*>(&ss), &len)
                       : getsockname(fd, reinterpret_cast<sockaddr*>(&ss), &len);
    if (r != 0) return false;
    if (ss.ss_family == AF_INET) {
        out = reinterpret_cast<const sockaddr_in*>(&ss)->sin_addr.s_addr;
        return true;
    }
#if CONFIG_LWIP_IPV6
    if (ss.ss_family == AF_INET6) {
        const uint8_t* b = reinterpret_cast<const sockaddr_in6*>(&ss)->sin6_addr.s6_addr;
        static const uint8_t kMapped[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xFF, 0xFF};
        if (std::memcmp(b, kMapped, sizeof(kMapped)) != 0) return false;
        std::memcpy(&out, b + 12, sizeof(out));
        return true;
    }
#endif
    return false;
}

bool parse_sha256_hex(const char* hex, uint8_t out[32]) {
    if (std::strlen(hex) != 64) return false;
    for (int i = 0; i < 32; ++i) {
        unsigned v = 0;
        for (int k = 0; k < 2; ++k) {
            const char c = hex[i * 2 + k];
            unsigned d;
            if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') d = static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') d = static_cast<unsigned>(c - 'A' + 10);
            else return false;
            v = (v << 4) | d;
        }
        out[i] = static_cast<uint8_t>(v);
    }
    return true;
}

esp_err_t version_get(httpd_req_t* req) {
    char json[192];
    std::snprintf(json, sizeof(json),
                  "{\"ok\":true,\"running\":\"%s\",\"next\":\"%s\",\"max_image\":%u}",
                  ota_running_partition(),
                  esp_ota_get_next_update_partition(nullptr)
                      ? esp_ota_get_next_update_partition(nullptr)->label
                      : "none",
                  static_cast<unsigned>(kMaxImage));
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, json);
}

esp_err_t ota_post(httpd_req_t* req) {
    if (!http_req_from_softap(req)) {
        char pin[16] = {};
        if (httpd_req_get_hdr_value_str(req, "X-VTG-Pin", pin, sizeof(pin)) != ESP_OK ||
            !http_pin_matches(pin)) {
            return fail(req, "403 Forbidden", "missing or wrong X-VTG-Pin");
        }
    }

    char sha_hex[72] = {};
    uint8_t expected[32] = {};
    if (httpd_req_get_hdr_value_str(req, "X-SHA256", sha_hex, sizeof(sha_hex)) != ESP_OK ||
        !parse_sha256_hex(sha_hex, expected)) {
        return fail(req, "400 Bad Request", "missing or malformed X-SHA256 header");
    }

    if (req->content_len <= 0) {
        return fail(req, "400 Bad Request", "empty body: send the raw .bin");
    }
    if (static_cast<size_t>(req->content_len) > kMaxImage) {
        return fail(req, "413 Payload Too Large", "image larger than OTA partition");
    }

    const esp_partition_t* part = esp_ota_get_next_update_partition(nullptr);
    if (!part) {
        return fail(req, "500 Internal Server Error", "no OTA partition");
    }

    ESP_LOGI(kTag, "update start: %d bytes -> %s", req->content_len, part->label);

    esp_ota_handle_t handle = 0;
    esp_err_t err = esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &handle);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "esp_ota_begin: %s", esp_err_to_name(err));
        return fail(req, "500 Internal Server Error", "esp_ota_begin failed");
    }

    char* buf = static_cast<char*>(std::malloc(kChunk));
    if (!buf) {
        esp_ota_abort(handle);
        return fail(req, "500 Internal Server Error", "out of memory");
    }

    mbedtls_sha256_context sha;
    mbedtls_sha256_init(&sha);
    mbedtls_sha256_starts(&sha, 0);

    auto abort_with = [&](const char* status, const char* msg) {
        std::free(buf);
        mbedtls_sha256_free(&sha);
        esp_ota_abort(handle);
        return fail(req, status, msg);
    };

    int remaining = req->content_len;
    int written = 0;
    int last_percent = -10;
    int timeouts = 0;
    bool first = true;

    while (remaining > 0) {
        const int want = remaining < static_cast<int>(kChunk) ? remaining : static_cast<int>(kChunk);
        const int got = httpd_req_recv(req, buf, want);
        if (got == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts <= kMaxRecvTimeouts) continue;
        if (got <= 0) {
            ESP_LOGE(kTag, "recv failed at %d/%d", written, req->content_len);
            return abort_with("500 Internal Server Error", "upload interrupted");
        }
        timeouts = 0;

        if (first) {
            first = false;
            if (static_cast<unsigned char>(buf[0]) != 0xE9) {
                return abort_with("400 Bad Request",
                                  "not an ESP32 image (expected 0xE9 magic). "
                                  "Send build/verta_glasses.bin, not a merged/flash image.");
            }
        }

        mbedtls_sha256_update(&sha, reinterpret_cast<const unsigned char*>(buf),
                              static_cast<size_t>(got));
        err = esp_ota_write(handle, buf, static_cast<size_t>(got));
        if (err != ESP_OK) {
            ESP_LOGE(kTag, "esp_ota_write: %s", esp_err_to_name(err));
            return abort_with("500 Internal Server Error", "flash write failed");
        }

        written += got;
        remaining -= got;
        const int percent = written * 100 / req->content_len;
        if (percent >= last_percent + 10) {
            last_percent = percent;
            ESP_LOGI(kTag, "%d%% (%d/%d)", percent, written, req->content_len);
        }
    }
    std::free(buf);

    uint8_t actual[32] = {};
    mbedtls_sha256_finish(&sha, actual);
    mbedtls_sha256_free(&sha);

    err = esp_ota_end(handle);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "esp_ota_end: %s", esp_err_to_name(err));
        return fail(req, "400 Bad Request", "image validation failed");
    }

    uint8_t diff = 0;
    for (int i = 0; i < 32; ++i) diff |= static_cast<uint8_t>(actual[i] ^ expected[i]);
    if (diff != 0) {
        return fail(req, "400 Bad Request", "SHA-256 mismatch: boot partition unchanged");
    }

    err = esp_ota_set_boot_partition(part);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "set_boot_partition: %s", esp_err_to_name(err));
        return fail(req, "500 Internal Server Error", "cannot switch boot partition");
    }

    ESP_LOGI(kTag, "update complete (%d bytes) -> %s, rebooting", written, part->label);
    httpd_resp_set_type(req, "application/json");
    httpd_resp_sendstr(req, "{\"ok\":true,\"reboot\":true}");
    xTaskCreate(reboot_task, "ota_reboot", 2048, nullptr, 3, nullptr);
    return ESP_OK;
}

}  // namespace

void http_auth_set_pin(const std::string& pin) { g_pin = pin; }

bool http_pin_matches(const char* given) {
    if (!given || g_pin.size() != 6) return false;
    const size_t n = strnlen(given, 16);
    uint8_t diff = n == g_pin.size() ? 0 : 1;
    for (size_t i = 0; i < g_pin.size(); ++i) {
        diff |= static_cast<uint8_t>((i < n ? given[i] : 0) ^ g_pin[i]);
    }
    return diff == 0;
}

bool http_req_from_softap(httpd_req_t* req) {
    esp_netif_t* ap = esp_netif_get_handle_from_ifkey("WIFI_AP_DEF");
    if (!ap || !esp_netif_is_netif_up(ap)) return false;
    esp_netif_ip_info_t ap_ip = {};
    if (esp_netif_get_ip_info(ap, &ap_ip) != ESP_OK || ap_ip.ip.addr == 0) return false;

    const int fd = httpd_req_to_sockfd(req);
    uint32_t peer = 0;
    uint32_t local = 0;
    if (!sock_ipv4(fd, true, peer) || !sock_ipv4(fd, false, local)) return false;
    if (local != ap_ip.ip.addr) return false;
    const uint32_t mask = ap_ip.netmask.addr;
    if ((peer & mask) != (ap_ip.ip.addr & mask)) return false;

    // A LAN that uses the softAP subnet would make the check ambiguous.
    esp_netif_t* sta = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_netif_ip_info_t sta_ip = {};
    if (sta && esp_netif_get_ip_info(sta, &sta_ip) == ESP_OK && sta_ip.ip.addr != 0 &&
        (sta_ip.ip.addr & mask) == (ap_ip.ip.addr & mask)) {
        return false;
    }
    return true;
}

const char* ota_running_partition() {
    const esp_partition_t* p = esp_ota_get_running_partition();
    return p ? p->label : "unknown";
}

httpd_handle_t ota_server_handle() { return g_server; }

void ota_boot_confirm() {
#if CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
    const esp_err_t err = esp_ota_mark_app_valid_cancel_rollback();
    if (err == ESP_OK) {
        ESP_LOGI(kTag, "running image marked valid");
    } else {
        ESP_LOGW(kTag, "mark valid failed: %s", esp_err_to_name(err));
    }
#endif
    ESP_LOGI(kTag, "running partition: %s", ota_running_partition());
}

esp_err_t ota_register_handlers(httpd_handle_t server) {
    if (!server) return ESP_ERR_INVALID_ARG;

    httpd_uri_t ota = {};
    ota.uri = "/ota";
    ota.method = HTTP_POST;
    ota.handler = ota_post;
    esp_err_t err = httpd_register_uri_handler(server, &ota);
    if (err != ESP_OK) return err;

    httpd_uri_t ver = {};
    ver.uri = "/version";
    ver.method = HTTP_GET;
    ver.handler = version_get;
    return httpd_register_uri_handler(server, &ver);
}

esp_err_t ota_start(uint16_t port) {
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.server_port = port;
    cfg.lru_purge_enable = true;
    cfg.stack_size = 8192;
    cfg.recv_wait_timeout = 30;
    cfg.send_wait_timeout = 30;
    cfg.max_uri_handlers = 8;
    cfg.max_open_sockets = 4;

    esp_err_t err = httpd_start(&g_server, &cfg);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "httpd_start: %s", esp_err_to_name(err));
        return err;
    }
    err = ota_register_handlers(g_server);
    if (err != ESP_OK) {
        httpd_stop(g_server);
        g_server = nullptr;
        return err;
    }
    ESP_LOGI(kTag, "OTA ready: http://<device-ip>:%u/ota", port);
    return ESP_OK;
}

}  // namespace vtg
