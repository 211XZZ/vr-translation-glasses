#include "vtg/ota.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace vtg {
namespace {

constexpr const char* kTag = "ota";
constexpr size_t kChunk = 4096;
constexpr size_t kMaxImage = 0x300000;  // ota_0/ota_1 partition size

httpd_handle_t g_server = nullptr;

void reboot_task(void*) {
    vTaskDelay(pdMS_TO_TICKS(800));
    esp_restart();
}

esp_err_t fail(httpd_req_t* req, const char* status, const char* msg) {
    ESP_LOGE(kTag, "%s", msg);
    httpd_resp_set_status(req, status);
    return httpd_resp_sendstr(req, msg);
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

    int remaining = req->content_len;
    int written = 0;
    int last_percent = -10;
    bool first = true;

    while (remaining > 0) {
        const int want = remaining < static_cast<int>(kChunk) ? remaining : static_cast<int>(kChunk);
        const int got = httpd_req_recv(req, buf, want);
        if (got == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (got <= 0) {
            std::free(buf);
            esp_ota_abort(handle);
            ESP_LOGE(kTag, "recv failed at %d/%d", written, req->content_len);
            return fail(req, "500 Internal Server Error", "upload interrupted");
        }

        if (first) {
            first = false;
            if (static_cast<unsigned char>(buf[0]) != 0xE9) {
                std::free(buf);
                esp_ota_abort(handle);
                return fail(req, "400 Bad Request",
                            "not an ESP32 image (expected 0xE9 magic). "
                            "Send build/verta_glasses.bin, not a merged/flash image.");
            }
        }

        err = esp_ota_write(handle, buf, static_cast<size_t>(got));
        if (err != ESP_OK) {
            std::free(buf);
            esp_ota_abort(handle);
            ESP_LOGE(kTag, "esp_ota_write: %s", esp_err_to_name(err));
            return fail(req, "500 Internal Server Error", "flash write failed");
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

    err = esp_ota_end(handle);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "esp_ota_end: %s", esp_err_to_name(err));
        return fail(req, "400 Bad Request", "image validation failed");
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
