#pragma once

#include "driver/uart.h"
#include "vtg/display.h"

namespace vtg {

// Text bridge for display driver boards (HDMI/MIPI controller with its own
// font engine, e.g. the GLARE HUD).  Line protocol, 115200 8N1:
//   CLR
//   L <utf8 text>
//   SHOW
//   BRIGHT <0-255>
//   POWER <0|1>
// The board owns wrapping/scrolling; we only send the visible lines.
class BridgeDisplay final : public Display {
public:
    BridgeDisplay(int tx, int rx, int en, int baud);
    ~BridgeDisplay() override;

    esp_err_t init() override;
    DisplayInfo info() const override;
    esp_err_t show_bitmap(const Framebuffer& fb) override;
    esp_err_t show_lines(const std::vector<std::string>& lines) override;
    esp_err_t set_brightness(uint8_t level) override;
    esp_err_t set_power(bool on) override;

private:
    esp_err_t send(const std::string& s);

    int tx_;
    int rx_;
    int en_;
    int baud_;
    uart_port_t port_ = UART_NUM_1;
    bool on_ = true;
};

}  // namespace vtg
