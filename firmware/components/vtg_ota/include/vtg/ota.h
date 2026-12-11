#pragma once
// Over-the-air firmware update over plain HTTP on the local network.
//
// The glasses expose POST /ota (raw application image, e.g. verta_glasses.bin).
// Works both in provisioning AP mode (http://192.168.4.1/ota) and after the
// glasses joined Wi-Fi (http://<device-ip>/ota).
//
// This is a LAN-only convenience endpoint: it is not authenticated, so do not
// expose port 80 to the internet.

#include <cstdint>

#include "esp_err.h"
#include "esp_http_server.h"

namespace vtg {

// Attach /ota and /version handlers to an existing HTTP server.
esp_err_t ota_register_handlers(httpd_handle_t server);

// Start a dedicated HTTP server (used after Wi-Fi STA connect).
esp_err_t ota_start(uint16_t port = 80);

// Handle of the server started by ota_start(), or nullptr.  Other components
// mount their own handlers on it (e.g. the LAN settings page).
httpd_handle_t ota_server_handle();

// Call once at boot. Marks the running image valid when rollback is enabled.
void ota_boot_confirm();

// Human-readable running partition, e.g. "ota_0".
const char* ota_running_partition();

}  // namespace vtg
