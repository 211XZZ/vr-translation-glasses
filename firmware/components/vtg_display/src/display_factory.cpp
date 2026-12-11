#include <memory>

#include "bridge_display.h"
#include "sdkconfig.h"
#include "ssd1306.h"
#include "vtg/board.h"
#include "vtg/display.h"

namespace vtg {
namespace {

class NullDisplay final : public Display {
public:
    esp_err_t init() override { return ESP_OK; }
    DisplayInfo info() const override { return {}; }
    esp_err_t show_bitmap(const Framebuffer& fb) override {
        (void)fb;
        return ESP_OK;
    }
    esp_err_t show_lines(const std::vector<std::string>& lines) override {
        (void)lines;
        return ESP_OK;
    }
    esp_err_t set_brightness(uint8_t) override { return ESP_OK; }
    esp_err_t set_power(bool) override { return ESP_OK; }
};

}  // namespace

std::unique_ptr<Display> create_display() {
    const auto& p = board_pins();
#if defined(CONFIG_VTG_DISPLAY_SSD1306)
#if defined(CONFIG_VTG_DISPLAY_MIRROR_X)
    constexpr bool kMirrorX = true;
#else
    constexpr bool kMirrorX = false;
#endif
    return std::make_unique<Ssd1306Display>(p.i2c_sda, p.i2c_scl,
                                            static_cast<uint8_t>(CONFIG_VTG_DISPLAY_I2C_ADDR),
                                            p.oled_rst, CONFIG_VTG_DISPLAY_WIDTH,
                                            CONFIG_VTG_DISPLAY_HEIGHT, kMirrorX);
#elif defined(CONFIG_VTG_DISPLAY_BRIDGE)
    return std::make_unique<BridgeDisplay>(p.bridge_tx, p.bridge_rx, p.bridge_en,
                                           CONFIG_VTG_BRIDGE_BAUD);
#else
    return std::make_unique<NullDisplay>();
#endif
}

}  // namespace vtg
