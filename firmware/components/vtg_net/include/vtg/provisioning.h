#pragma once
// First-boot provisioning: SoftAP + tiny HTTP form.  The glasses have no
// keyboard, so Wi-Fi credentials and the server URI must be set from a phone.

#include <cstdint>
#include <string>

#include "esp_err.h"
#include "esp_http_server.h"
#include "vtg/config.h"

namespace vtg {

// Starts an AP named "<prefix>-XXXX" with a captive HTTP server on :80.
// On save the device reboots into station mode.  Blocks while starting.
esp_err_t provisioning_start(ConfigStore& store, const std::string& ap_prefix);

// Mounts the settings page on an existing HTTP server (the one ota_start()
// created in station mode).  Here the Wi-Fi fields are optional: leaving them
// blank keeps the current network and only the server URI changes, so the
// translation address can be updated without wiping NVS and re-pairing.
esp_err_t settings_register_http(httpd_handle_t server, ConfigStore& store);

enum class ApRequest : uint8_t { None, Start, Stop };

// Fallback setup AP on the already-running Wi-Fi driver: the station keeps
// retrying while the AP is up, so a wrong password or a router reboot no
// longer strands the device.  Register the settings page first, otherwise the
// AP has nothing serving :80.
esp_err_t provisioning_fallback_start(ConfigStore& store, const std::string& ap_prefix);
void provisioning_fallback_stop();
bool provisioning_fallback_active();

// GET /ap and /ap/off only raise a request; the app task owns the Wi-Fi state
// and acts on it on the next loop iteration.
void provisioning_request_ap(bool on);
ApRequest provisioning_take_ap_request();

}  // namespace vtg
