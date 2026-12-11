#include "vtg/provisioning.h"

#include <atomic>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <string>

#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "wifi.h"
#include "vtg/ota.h"
#include "vtg/version.h"

namespace vtg {
namespace {

constexpr const char* kTag = "prov";
constexpr int kMaxRecvTimeouts = 3;
httpd_handle_t g_server = nullptr;
ConfigStore* g_store = nullptr;

// Fallback SoftAP state (only touched by the app task) and the request flag
// raised by POST /ap, /ap/off (httpd task).
bool g_ap_active = false;
esp_netif_t* g_ap_netif = nullptr;
std::atomic<int> g_ap_request{0};  // 0 = none, 1 = start, 2 = stop

std::string html_escape(const std::string& in);

const char* kForm = R"HTML(<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Verta setup</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;background:#0b0d10;color:#e8eaed;
margin:0;padding:24px;max-width:520px}
h1{font-size:22px;margin:0 0 4px}p{color:#9aa0a6;font-size:14px}
label{display:block;margin:16px 0 6px;font-size:13px;color:#9aa0a6}
input{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #2a2f36;
background:#15191e;color:#e8eaed;font-size:16px}
button{margin-top:22px;width:100%;padding:13px;border:0;border-radius:10px;
background:#4f8cff;color:#fff;font-size:16px;font-weight:600}
small{color:#6b7280;display:block;margin-top:18px;line-height:1.5}
</style></head><body>
<h1>Verta glasses</h1>
<p>Connect the glasses to your phone hotspot or Wi-Fi, then point them at the translation server.</p>
<form method="POST" action="/save">
<label>Wi-Fi name (SSID)</label>
<input name="ssid" autocomplete="off" maxlength="32" required>
<label>Wi-Fi password</label>
<input name="pass" type="password" autocomplete="off" maxlength="64">
<label>Second Wi-Fi name (optional, e.g. home + office)</label>
<input name="ssid2" autocomplete="off" maxlength="32" placeholder="blank = none">
<label>Second Wi-Fi password</label>
<input name="pass2" type="password" autocomplete="off" maxlength="64">
<label>Translation server (WebSocket URI)</label>
<input name="uri" value="ws://192.168.1.100:8765/v1" maxlength="191" required>
<button type="submit">Save &amp; restart</button>
</form>
<small>UDP fallback listens on port 4210. The same phone/server can send plain text or NDJSON.
The phone app also announces its address automatically; the server field is just the first target.</small>
</body></html>)HTML";

std::string url_decode(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    for (size_t i = 0; i < in.size(); ++i) {
        if (in[i] == '+') {
            out.push_back(' ');
        } else if (in[i] == '%' && i + 2 < in.size()) {
            const auto hex = [](char c) -> int {
                if (c >= '0' && c <= '9') return c - '0';
                if (c >= 'a' && c <= 'f') return c - 'a' + 10;
                if (c >= 'A' && c <= 'F') return c - 'A' + 10;
                return -1;
            };
            const int hi = hex(in[i + 1]);
            const int lo = hex(in[i + 2]);
            if (hi >= 0 && lo >= 0) {
                out.push_back(static_cast<char>((hi << 4) | lo));
                i += 2;
            } else {
                out.push_back(in[i]);
            }
        } else {
            out.push_back(in[i]);
        }
    }
    return out;
}

std::string form_value(const std::string& body, const std::string& key) {
    size_t pos = 0;
    while (pos < body.size()) {
        size_t end = body.find('&', pos);
        if (end == std::string::npos) end = body.size();
        const std::string pair = body.substr(pos, end - pos);
        const size_t eq = pair.find('=');
        if (eq != std::string::npos && pair.substr(0, eq) == key) {
            return url_decode(pair.substr(eq + 1));
        }
        pos = end + 1;
    }
    return {};
}

void reboot_task(void*) {
    vTaskDelay(pdMS_TO_TICKS(1500));
    esp_restart();
}

esp_err_t send_error(httpd_req_t* req, const char* status, const char* msg) {
    httpd_resp_set_status(req, status);
    httpd_resp_set_type(req, "text/plain");
    return httpd_resp_sendstr(req, msg);
}

// SoftAP clients are trusted; LAN requests must carry the device PIN.
bool authorized(httpd_req_t* req, const std::string& body) {
    if (http_req_from_softap(req)) return true;
    return http_pin_matches(form_value(body, "pin").c_str());
}

esp_err_t forbidden(httpd_req_t* req) {
    return send_error(req, "403 Forbidden", "Wrong or missing PIN (shown on the setup screen).");
}

// nullptr when all values fit, otherwise a message for the user.
const char* check_lengths(const std::string& ssid, const std::string& pass,
                          const std::string& ssid2, const std::string& pass2,
                          const std::string& uri) {
    if (!ConfigStore::wifi_valid(ssid, pass) || !ConfigStore::wifi_valid(ssid2, pass2)) {
        return "Wi-Fi name must be at most 32 bytes and password at most 64.";
    }
    if (!ConfigStore::uri_valid(uri)) return "Server URI is too long (max 191 bytes).";
    return nullptr;
}

esp_err_t root_get(httpd_req_t* req) {
    std::string page = kForm;
    // Pre-fill the server URI with the stored one.  The hard-coded default in
    // the template used to overwrite an already configured address whenever
    // the AP form was saved again.
    if (g_store) {
        const std::string saved = g_store->load().ws_uri;
        if (!saved.empty()) {
            const std::string from = "value=\"ws://192.168.1.100:8765/v1\"";
            const size_t pos = page.find(from);
            if (pos != std::string::npos) {
                page.replace(pos, from.size(), "value=\"" + html_escape(saved) + "\"");
            }
        }
    }
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, page.data(), static_cast<ssize_t>(page.size()));
}

esp_err_t status_get(httpd_req_t* req) {
    char json[192];
    std::snprintf(json, sizeof(json),
                  "{\"ok\":true,\"fw\":\"%s\",\"board\":\"%s\",\"id\":\"%s\"}", VTG_FW_VERSION,
                  "verta", g_store ? g_store->device_id().c_str() : "unknown");
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, json);
}

// Reads exactly Content-Length bytes into buf (NUL terminated).  One recv()
// can return only part of the body: phone browsers often split the form across
// TCP segments, and a short read would silently truncate the SSID/URI.
bool read_body(httpd_req_t* req, char* buf, size_t cap, bool allow_empty = false) {
    if (req->content_len <= 0) {
        buf[0] = 0;
        return allow_empty;
    }
    if (static_cast<size_t>(req->content_len) >= cap) return false;
    const size_t want = static_cast<size_t>(req->content_len);
    size_t got = 0;
    int timeouts = 0;
    while (got < want) {
        const int n = httpd_req_recv(req, buf + got, want - got);
        if (n == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts <= kMaxRecvTimeouts) continue;
        if (n <= 0) return false;
        timeouts = 0;
        got += static_cast<size_t>(n);
    }
    buf[got] = 0;
    return true;
}

void restart_soon() {
    xTaskCreate(reboot_task, "prov_reboot", 2048, nullptr, 3, nullptr);
}

esp_err_t save_post(httpd_req_t* req) {
    char body[1024];
    if (!read_body(req, body, sizeof(body))) {
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "empty or oversized body");
    }

    const std::string raw(body);
    if (!authorized(req, raw)) return forbidden(req);
    const std::string ssid = form_value(raw, "ssid");
    const std::string pass = form_value(raw, "pass");
    const std::string ssid2 = form_value(raw, "ssid2");
    const std::string pass2 = form_value(raw, "pass2");
    std::string uri = form_value(raw, "uri");

    if (ssid.empty()) {
        return send_error(req, "400 Bad Request", "SSID is required. Go back and retry.");
    }
    // An emptied field means "keep the stored value", not "reset to the
    // built-in default": the URI is prefilled, so blank = leave it alone.
    if (uri.empty() && g_store) uri = g_store->load().ws_uri;
    if (uri.rfind("ws://", 0) != 0 && uri.rfind("wss://", 0) != 0) {
        return send_error(req, "400 Bad Request", "Server URI must start with ws:// or wss://");
    }
    if (const char* msg = check_lengths(ssid, pass, ssid2, pass2, uri)) {
        return send_error(req, "400 Bad Request", msg);
    }

    if (g_store) {
        esp_err_t err = g_store->set_wifi(ssid, pass);
        if (err == ESP_OK && !ssid2.empty()) err = g_store->set_wifi2(ssid2, pass2);
        if (err == ESP_OK) err = g_store->set_ws_uri(uri);
        if (err != ESP_OK) {
            ESP_LOGE(kTag, "save failed: %s", esp_err_to_name(err));
            return send_error(req, "500 Internal Server Error", "Could not save settings.");
        }
    }
    ESP_LOGI(kTag, "saved ssid=%s uri=%s", ssid.c_str(), uri.c_str());
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_sendstr(req,
                       "<h2>Saved.</h2><p>The glasses will restart and connect.</p>");
    restart_soon();
    return ESP_OK;
}

// --------------------------------------------------------------------------- //
// Settings page mounted in station mode.
// Once Wi-Fi credentials are saved the SoftAP is gone, so without this the
// server URI could only be changed by erasing NVS over USB and re-pairing.
// --------------------------------------------------------------------------- //

ConfigStore* g_lan_store = nullptr;

std::string html_escape(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    for (const char ch : in) {
        switch (ch) {
            case '&': out += "&amp;"; break;
            case '<': out += "&lt;"; break;
            case '>': out += "&gt;"; break;
            case '"': out += "&quot;"; break;
            case '\'': out += "&#39;"; break;
            default: out.push_back(ch);
        }
    }
    return out;
}

esp_err_t lan_root_get(httpd_req_t* req) {
    DeviceConfig cfg;
    if (g_lan_store) cfg = g_lan_store->load();
    const std::string ssid = html_escape(cfg.wifi_ssid);
    const std::string ssid2 = html_escape(cfg.wifi2_ssid);
    const std::string uri = html_escape(cfg.ws_uri);
    const bool need_pin = !http_req_from_softap(req);

    std::string page;
    page.reserve(2200);
    page +=
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<title>Verta settings</title><style>"
        "body{font-family:-apple-system,system-ui,sans-serif;background:#0b0d10;"
        "color:#e8eaed;margin:0;padding:24px;max-width:520px}"
        "h1{font-size:22px;margin:0 0 4px}p,small{color:#9aa0a6;font-size:14px}"
        "label{display:block;margin:16px 0 6px;font-size:13px;color:#9aa0a6}"
        "input{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;"
        "border:1px solid #2a2f36;background:#15191e;color:#e8eaed;font-size:16px}"
        "input[type=checkbox]{width:auto;margin-right:8px}"
        "button{margin-top:22px;width:100%;padding:13px;border:0;border-radius:10px;"
        "background:#4f8cff;color:#fff;font-size:16px;font-weight:600}"
        "small{display:block;margin-top:18px;line-height:1.5}"
        "</style></head><body><h1>Verta glasses</h1>"
        "<p>Wi-Fi is already set up. Change the translation server here; leave the "
        "Wi-Fi fields empty to keep the current network.</p>"
        "<form method=\"POST\" action=\"/save\">";
    if (need_pin) {
        page +=
            "<label>Device PIN (shown on the glasses' setup screen)</label>"
            "<input name=\"pin\" inputmode=\"numeric\" maxlength=\"6\" autocomplete=\"off\" "
            "required>";
    }
    page +=
        "<label>Translation server (WebSocket URI)</label>"
        "<input name=\"uri\" value=\"" + uri + "\" maxlength=\"191\" required>"
        "<label>Wi-Fi name (blank = keep)</label>"
        "<input name=\"ssid\" placeholder=\"" + ssid + "\" maxlength=\"32\" autocomplete=\"off\">"
        "<label>Wi-Fi password (blank = keep)</label>"
        "<input name=\"pass\" type=\"password\" maxlength=\"64\" autocomplete=\"off\">"
        "<label>Second Wi-Fi name (blank = keep)</label>"
        "<input name=\"ssid2\" placeholder=\"" + ssid2 + "\" maxlength=\"32\" autocomplete=\"off\">"
        "<label>Second Wi-Fi password</label>"
        "<input name=\"pass2\" type=\"password\" maxlength=\"64\" autocomplete=\"off\">"
        "<label><input type=\"checkbox\" name=\"clear2\" value=\"1\">Remove second Wi-Fi</label>"
        "<button type=\"submit\">Save &amp; restart</button></form>"
        "<small>Connected to <b>" + ssid + "</b>. The device restarts after saving."
        "</small></body></html>";

    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, page.data(), static_cast<ssize_t>(page.size()));
}

esp_err_t lan_save_post(httpd_req_t* req) {
    char body[1024];
    if (!read_body(req, body, sizeof(body))) {
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "empty or oversized body");
    }

    const std::string raw(body);
    if (!authorized(req, raw)) return forbidden(req);
    const std::string ssid = form_value(raw, "ssid");
    const std::string pass = form_value(raw, "pass");
    const std::string ssid2 = form_value(raw, "ssid2");
    const std::string pass2 = form_value(raw, "pass2");
    const std::string uri = form_value(raw, "uri");
    const bool clear2 = form_value(raw, "clear2") == "1";

    if (uri.empty()) {
        return send_error(req, "400 Bad Request", "Server URI is required.");
    }
    if (uri.rfind("ws://", 0) != 0 && uri.rfind("wss://", 0) != 0) {
        return send_error(req, "400 Bad Request", "Server URI must start with ws:// or wss://");
    }
    if (const char* msg = check_lengths(ssid, pass, ssid2, pass2, uri)) {
        return send_error(req, "400 Bad Request", msg);
    }

    if (g_lan_store) {
        esp_err_t err = ESP_OK;
        if (!ssid.empty()) err = g_lan_store->set_wifi(ssid, pass);
        if (err == ESP_OK && clear2) {
            err = g_lan_store->set_wifi2("", "");
        } else if (err == ESP_OK && !ssid2.empty()) {
            err = g_lan_store->set_wifi2(ssid2, pass2);
        }
        if (err == ESP_OK) err = g_lan_store->set_ws_uri(uri);
        if (err != ESP_OK) {
            ESP_LOGE(kTag, "lan save failed: %s", esp_err_to_name(err));
            return send_error(req, "500 Internal Server Error", "Could not save settings.");
        }
    }
    ESP_LOGI(kTag, "lan settings saved: ssid=%s ssid2=%s uri=%s",
             ssid.empty() ? "(unchanged)" : ssid.c_str(),
             clear2 ? "(cleared)" : (ssid2.empty() ? "(unchanged)" : ssid2.c_str()), uri.c_str());
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_sendstr(req, "<h2>Saved.</h2><p>Restarting...</p>");
    restart_soon();
    return ESP_OK;
}

// POST /ap and /ap/off only raise a flag: the app task owns the Wi-Fi state and
// opens/closes the fallback AP on its next loop iteration.
esp_err_t ap_request_post(httpd_req_t* req, int request) {
    char body[128];
    if (!read_body(req, body, sizeof(body), true)) {
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "oversized body");
    }
    if (!authorized(req, body)) return forbidden(req);
    g_ap_request.store(request);
    httpd_resp_set_type(req, "text/plain");
    return httpd_resp_sendstr(req, request == 1
                                       ? "opening setup AP: http://192.168.4.1/ "
                                         "(SSID and password on the glasses' screen)\n"
                                       : "closing setup AP\n");
}

esp_err_t ap_on_post(httpd_req_t* req) { return ap_request_post(req, 1); }
esp_err_t ap_off_post(httpd_req_t* req) { return ap_request_post(req, 2); }

// Applies the SoftAP config and starts (or re-starts) the radio in `mode`.
// esp_wifi_start() answers ESP_ERR_WIFI_STATE when the driver already runs,
// which is expected on the fallback path.
esp_err_t start_ap_mode(const std::string& ssid, const std::string& pass, wifi_mode_t mode) {
    wifi_config_t ap = {};
    std::strncpy(reinterpret_cast<char*>(ap.ap.ssid), ssid.c_str(), sizeof(ap.ap.ssid) - 1);
    ap.ap.ssid_len = static_cast<uint8_t>(ssid.size());
    std::strncpy(reinterpret_cast<char*>(ap.ap.password), pass.c_str(),
                 sizeof(ap.ap.password) - 1);
    ap.ap.channel = 1;
    ap.ap.max_connection = 4;
    ap.ap.authmode = WIFI_AUTH_WPA2_PSK;
    ap.ap.pmf_cfg.required = false;

    esp_err_t err = esp_wifi_set_mode(mode);
    if (err != ESP_OK) return err;
    err = esp_wifi_set_config(WIFI_IF_AP, &ap);
    if (err != ESP_OK) return err;
    err = esp_wifi_start();
    if (err != ESP_OK && err != ESP_ERR_WIFI_STATE) return err;
    return ESP_OK;
}

esp_err_t start_ap(const std::string& prefix, const std::string& device_id) {
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK) return err;
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;
    if (!esp_netif_create_default_wifi_ap()) return ESP_FAIL;

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init);
    if (err != ESP_OK) return err;

    const std::string ssid = provisioning_ap_ssid(prefix, device_id);
    err = start_ap_mode(ssid, provisioning_ap_password(device_id), WIFI_MODE_AP);
    if (err != ESP_OK) return err;

    ESP_LOGI(kTag, "AP \"%s\" (password on screen) -> http://192.168.4.1/", ssid.c_str());
    return ESP_OK;
}

}  // namespace

std::string provisioning_ap_ssid(const std::string& prefix, const std::string& device_id) {
    const std::string suffix =
        device_id.size() >= 4 ? device_id.substr(device_id.size() - 4) : "0000";
    return prefix + "-" + suffix;
}

std::string provisioning_ap_password(const std::string& device_id) {
    std::string tail = device_id.size() >= 6 ? device_id.substr(device_id.size() - 6) : "000000";
    for (char& c : tail) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return "vtg-" + tail;
}

esp_err_t provisioning_start(ConfigStore& store, const std::string& ap_prefix) {
    g_store = &store;
    http_auth_set_pin(store.pin());
    esp_err_t err = start_ap(ap_prefix, store.device_id());
    if (err != ESP_OK) return err;

    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.server_port = 80;
    cfg.lru_purge_enable = true;
    cfg.stack_size = 8192;
    cfg.max_open_sockets = 4;
    // The request-header limit is a build-time setting in ESP-IDF
    // (CONFIG_HTTPD_MAX_REQ_HDR_LEN), not a field of httpd_config_t.  The 512
    // byte default is too small for mobile browsers: their POST /save carries
    // ~1 KB of headers and the server answers 431 "Request Header Fields Too
    // Large".  sdkconfig.defaults raises it to 4096.
    cfg.recv_wait_timeout = 30;
    cfg.send_wait_timeout = 30;
    err = httpd_start(&g_server, &cfg);
    if (err != ESP_OK) return err;

    httpd_uri_t root = {};
    root.uri = "/";
    root.method = HTTP_GET;
    root.handler = root_get;
    httpd_register_uri_handler(g_server, &root);

    httpd_uri_t status = {};
    status.uri = "/status";
    status.method = HTTP_GET;
    status.handler = status_get;
    httpd_register_uri_handler(g_server, &status);

    httpd_uri_t save = {};
    save.uri = "/save";
    save.method = HTTP_POST;
    save.handler = save_post;
    httpd_register_uri_handler(g_server, &save);

    // Firmware updates work even before Wi-Fi credentials are set.
    ota_register_handlers(g_server);

    return ESP_OK;
}

esp_err_t settings_register_http(httpd_handle_t server, ConfigStore& store) {
    if (!server) return ESP_ERR_INVALID_ARG;
    g_lan_store = &store;
    http_auth_set_pin(store.pin());

    httpd_uri_t root = {};
    root.uri = "/";
    root.method = HTTP_GET;
    root.handler = lan_root_get;
    esp_err_t err = httpd_register_uri_handler(server, &root);
    if (err != ESP_OK) return err;

    httpd_uri_t save = {};
    save.uri = "/save";
    save.method = HTTP_POST;
    save.handler = lan_save_post;
    err = httpd_register_uri_handler(server, &save);
    if (err != ESP_OK) return err;

    httpd_uri_t ap_on = {};
    ap_on.uri = "/ap";
    ap_on.method = HTTP_POST;
    ap_on.handler = ap_on_post;
    err = httpd_register_uri_handler(server, &ap_on);
    if (err != ESP_OK) return err;

    httpd_uri_t ap_off = {};
    ap_off.uri = "/ap/off";
    ap_off.method = HTTP_POST;
    ap_off.handler = ap_off_post;
    return httpd_register_uri_handler(server, &ap_off);
}

esp_err_t provisioning_fallback_start(ConfigStore& store, const std::string& ap_prefix) {
    g_lan_store = &store;  // the settings page must work while the AP is up
    if (g_ap_active) return ESP_OK;

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK) return err;
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;

    if (!g_ap_netif) {
        g_ap_netif = esp_netif_create_default_wifi_ap();
        if (!g_ap_netif) return ESP_FAIL;
    }

    // In this path the station driver is already running, so both "already
    // initialised" and "already started" are expected and harmless.
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    const esp_err_t werr = esp_wifi_init(&init);
    if (werr != ESP_OK && werr != ESP_ERR_WIFI_INIT_STATE) return werr;

    const std::string ssid = provisioning_ap_ssid(ap_prefix, store.device_id());
    err = start_ap_mode(ssid, provisioning_ap_password(store.device_id()), WIFI_MODE_APSTA);
    if (err != ESP_OK) return err;

    // APSTA mode: the automatic reconnect loop is paused (every retry scans
    // and drags the AP channel around); the app retries the station
    // periodically instead via NetService::retry_wifi().
    wifi_pause_reconnect(true);
    g_ap_active = true;
    ESP_LOGW(kTag, "fallback AP \"%s\" up -> http://192.168.4.1/", ssid.c_str());
    return ESP_OK;
}

void provisioning_fallback_stop() {
    if (!g_ap_active) return;
    // Resume the station reconnect loop before dropping back to STA mode, so
    // the next disconnect (or an immediate esp_wifi_connect()) retries again.
    wifi_pause_reconnect(false);
    const esp_err_t err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err != ESP_OK) {
        ESP_LOGW(kTag, "could not close fallback AP: %s", esp_err_to_name(err));
        return;
    }
    g_ap_active = false;
    ESP_LOGI(kTag, "fallback AP closed");
    esp_wifi_connect();
}

bool provisioning_fallback_active() { return g_ap_active; }

int provisioning_ap_clients() {
    if (!g_ap_active) return 0;
    wifi_sta_list_t list = {};
    if (esp_wifi_ap_get_sta_list(&list) != ESP_OK) return 0;
    return list.num;
}

void provisioning_request_ap(bool on) { g_ap_request.store(on ? 1 : 2); }

ApRequest provisioning_take_ap_request() {
    const int v = g_ap_request.exchange(0);
    if (v == 1) return ApRequest::Start;
    if (v == 2) return ApRequest::Stop;
    return ApRequest::None;
}

}  // namespace vtg
