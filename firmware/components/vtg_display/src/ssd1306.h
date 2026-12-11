#pragma once

#include <vector>

#include "driver/i2c_master.h"
#include "vtg/display.h"

namespace vtg {

class Ssd1306Display final : public Display {
public:
    // mirror_x pre-flips the panel for the HUD combiner (single reflection).
    Ssd1306Display(int sda, int scl, uint8_t addr, int rst, int width, int height,
                   bool mirror_x = true);
    ~Ssd1306Display() override;

    esp_err_t init() override;
    DisplayInfo info() const override;
    esp_err_t show_bitmap(const Framebuffer& fb) override;
    esp_err_t set_brightness(uint8_t level) override;
    esp_err_t set_scroll(bool on) override;
    esp_err_t set_power(bool on) override;

private:
    esp_err_t cmd(uint8_t c);
    esp_err_t cmds(const uint8_t* data, size_t len);
    // Writes columns x0..x1 (inclusive) of one page.
    esp_err_t send_span(int page, int x0, int x1, const uint8_t* data);
    esp_err_t clear_panel();

    int sda_;
    int scl_;
    int rst_;
    int w_;
    int h_;
    int pages_;
    uint8_t addr_;
    bool mirror_x_ = true;
    bool on_ = true;
    // Set when a page transfer failed: the panel and shadow_ are out of sync,
    // so the next frame must rewrite every page instead of only the diff.
    bool force_full_ = false;
    uint8_t brightness_ = 0xCF;
    i2c_master_bus_handle_t bus_ = nullptr;
    i2c_master_dev_handle_t dev_ = nullptr;
    std::vector<uint8_t> shadow_;
    std::vector<uint8_t> page_;
    std::vector<uint8_t> tx_;
};

}  // namespace vtg
