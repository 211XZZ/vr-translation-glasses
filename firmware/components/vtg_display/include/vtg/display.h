#pragma once
// Display abstraction.  Two families are supported:
//   * bitmap panels  (SSD1306 now, SPI/QSPI micro-OLED later) -> show_bitmap()
//   * text bridges   (UART/HDMI driver board, GLARE-style)    -> show_lines()
// The application picks the path from DisplayInfo::bitmap.

#include <memory>
#include <string>
#include <vector>

#include "esp_err.h"
#include "vtg/framebuffer.h"

namespace vtg {

struct DisplayInfo {
    int width = 0;
    int height = 0;
    int max_lines = 3;
    bool bitmap = false;
    const char* name = "none";
};

class Display {
public:
    virtual ~Display() = default;
    virtual esp_err_t init() = 0;
    virtual DisplayInfo info() const = 0;
    virtual esp_err_t show_bitmap(const Framebuffer& fb) = 0;
    virtual esp_err_t show_lines(const std::vector<std::string>& lines) {
        (void)lines;
        return ESP_ERR_NOT_SUPPORTED;
    }
    virtual esp_err_t set_brightness(uint8_t level) = 0;
    /// Hardware horizontal scroll (SSD1306 moves GDDRAM itself, so the CPU
    /// writes nothing while the screen saver runs).
    virtual esp_err_t set_scroll(bool on) { (void)on; return ESP_OK; }
    virtual esp_err_t set_power(bool on) = 0;
};

std::unique_ptr<Display> create_display();

}  // namespace vtg
