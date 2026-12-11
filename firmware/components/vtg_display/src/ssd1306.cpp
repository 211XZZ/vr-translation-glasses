#include "ssd1306.h"

#include <algorithm>
#include <cstring>

#include "driver/gpio.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace vtg {
namespace {

constexpr const char* kTag = "ssd1306";

const uint8_t kInit[] = {
    0xAE,        // display off
    0xD5, 0x80,  // clock divide
    0xA8, 0x3F,  // multiplex (patched for height below)
    0xD3, 0x00,  // display offset
    0x40,        // start line 0
    0x8D, 0x14,  // charge pump on
    0x20, 0x00,  // horizontal addressing; writes are windowed with 0x21/0x22
    // 0xA0 / 0xA1 (segment remap) is sent in init(): the HUD combiner mirrors
    // the panel, so the mapping depends on VTG_DISPLAY_MIRROR_X.
    0xC8,        // COM scan direction
    0xDA, 0x12,  // COM pins
    0x81, 0xCF,  // contrast
    0xD9, 0xF1,  // pre-charge
    0xDB, 0x40,  // VCOMH
    0xA4,        // display follows RAM
    0xA6,        // normal (not inverted)
    0xAF,        // display on
};

}  // namespace

Ssd1306Display::Ssd1306Display(int sda, int scl, uint8_t addr, int rst, int width, int height,
                               bool mirror_x)
    : sda_(sda), scl_(scl), rst_(rst), w_(width), h_(height), addr_(addr), mirror_x_(mirror_x) {
    if (w_ <= 0 || w_ > 128) w_ = 128;
    if (h_ <= 0 || h_ > 64) h_ = 64;
    pages_ = h_ / 8;
    shadow_.assign(static_cast<size_t>(pages_) * w_, 0);
    page_.assign(static_cast<size_t>(w_), 0);
    tx_.reserve(static_cast<size_t>(w_) + 1);
}

Ssd1306Display::~Ssd1306Display() {
    if (dev_) i2c_master_bus_rm_device(dev_);
    if (bus_) i2c_del_master_bus(bus_);
}

esp_err_t Ssd1306Display::cmd(uint8_t c) { return cmds(&c, 1); }

esp_err_t Ssd1306Display::cmds(const uint8_t* data, size_t len) {
    if (!dev_) return ESP_ERR_INVALID_STATE;
    uint8_t tmp[33];
    // SSD1306 init sequences are longer than one control transfer allows on
    // some buses; split them into chunks with a 0x00 control byte each.
    while (len > 0) {
        const size_t n = len > sizeof(tmp) - 1 ? sizeof(tmp) - 1 : len;
        tmp[0] = 0x00;  // control: command stream
        std::memcpy(tmp + 1, data, n);
        const esp_err_t err = i2c_master_transmit(dev_, tmp, n + 1, 100);
        if (err != ESP_OK) return err;
        data += n;
        len -= n;
    }
    return ESP_OK;
}

esp_err_t Ssd1306Display::init() {
    if (sda_ < 0 || scl_ < 0) {
        ESP_LOGE(kTag, "I2C pins not configured");
        return ESP_ERR_INVALID_ARG;
    }

    i2c_master_bus_config_t bus_cfg = {};
    bus_cfg.i2c_port = I2C_NUM_0;
    bus_cfg.sda_io_num = static_cast<gpio_num_t>(sda_);
    bus_cfg.scl_io_num = static_cast<gpio_num_t>(scl_);
    bus_cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    bus_cfg.glitch_ignore_cnt = 7;
    bus_cfg.flags.enable_internal_pullup = true;
    esp_err_t err = i2c_new_master_bus(&bus_cfg, &bus_);
    if (err != ESP_OK) {
        ESP_LOGE(kTag, "i2c bus init failed: %s", esp_err_to_name(err));
        return err;
    }

    i2c_device_config_t dev_cfg = {};
    dev_cfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    dev_cfg.device_address = addr_;
    dev_cfg.scl_speed_hz = 400000;
    err = i2c_master_bus_add_device(bus_, &dev_cfg, &dev_);
    if (err != ESP_OK) return err;

    if (rst_ >= 0) {
        gpio_config_t io = {};
        io.pin_bit_mask = 1ULL << rst_;
        io.mode = GPIO_MODE_OUTPUT;
        gpio_config(&io);
        gpio_set_level(static_cast<gpio_num_t>(rst_), 0);
        vTaskDelay(pdMS_TO_TICKS(20));
        gpio_set_level(static_cast<gpio_num_t>(rst_), 1);
        vTaskDelay(pdMS_TO_TICKS(20));
    }

    err = cmds(kInit, sizeof(kInit));
    if (err != ESP_OK) {
        ESP_LOGE(kTag,
                 "SSD1306 not responding at 0x%02X (SDA=%d SCL=%d): %s",
                 addr_, sda_, scl_, esp_err_to_name(err));
        return err;
    }

    // The combiner film reflects the panel, which reverses the image left to
    // right.  0xA0 pre-mirrors the panel so the reflection reads correctly;
    // 0xA1 is the normal (direct view) segment mapping.
    const uint8_t remap = mirror_x_ ? 0xA0 : 0xA1;
    err = cmds(&remap, 1);
    if (err != ESP_OK) return err;

    // Patch multiplex ratio / COM pins for 32-row panels.
    if (h_ == 32) {
        const uint8_t patch[] = {0xA8, 0x1F, 0xDA, 0x02};
        err = cmds(patch, sizeof(patch));
        if (err != ESP_OK) return err;
    }

    err = set_brightness(brightness_);
    if (err != ESP_OK) return err;

    // The panel keeps its GDDRAM across MCU resets and powers up with
    // undefined content, while shadow_ starts at zero.  Without an explicit
    // clear, a page that is blank on screen but noise in the panel would look
    // "unchanged" to the diff below and the noise would stay on screen forever
    // (a dotted top row after every boot).
    err = clear_panel();
    if (err != ESP_OK) return err;

    ESP_LOGI(kTag, "ready %dx%d @0x%02X mirror=%d", w_, h_, addr_, mirror_x_ ? 1 : 0);
    return ESP_OK;
}

DisplayInfo Ssd1306Display::info() const {
    DisplayInfo i;
    i.width = w_;
    i.height = h_;
    i.max_lines = h_ / 16;
    i.bitmap = true;
    i.name = "ssd1306";
    return i;
}

esp_err_t Ssd1306Display::send_span(int page, int x0, int x1, const uint8_t* data) {
    if (!dev_) return ESP_ERR_INVALID_STATE;
    const uint8_t window[] = {0x21, static_cast<uint8_t>(x0), static_cast<uint8_t>(x1),
                              0x22, static_cast<uint8_t>(page), static_cast<uint8_t>(page)};
    const esp_err_t err = cmds(window, sizeof(window));
    if (err != ESP_OK) return err;
    const size_t len = static_cast<size_t>(x1 - x0 + 1);
    tx_.resize(len + 1);
    tx_[0] = 0x40;  // control: data stream
    std::memcpy(tx_.data() + 1, data, len);
    return i2c_master_transmit(dev_, tx_.data(), tx_.size(), 100);
}

esp_err_t Ssd1306Display::clear_panel() {
    if (!dev_) return ESP_ERR_INVALID_STATE;
    std::fill(page_.begin(), page_.end(), 0);
    std::fill(shadow_.begin(), shadow_.end(), 0);
    for (int page = 0; page < pages_; ++page) {
        const esp_err_t err = send_span(page, 0, w_ - 1, page_.data());
        if (err != ESP_OK) return err;
    }
    force_full_ = false;
    return ESP_OK;
}

esp_err_t Ssd1306Display::show_bitmap(const Framebuffer& fb) {
    if (!dev_ || !on_) return ESP_ERR_INVALID_STATE;

    const bool force = force_full_;
    esp_err_t last = ESP_OK;

    const int fb_w = std::min(w_, fb.width());
    const int stride = fb.stride();
    const uint8_t* src = fb.data();

    for (int page = 0; page < pages_; ++page) {
        // Row-major MSB-left framebuffer -> SSD1306 column bytes (LSB = top).
        std::fill(page_.begin(), page_.end(), 0);
        for (int bit = 0; bit < 8; ++bit) {
            const int y = page * 8 + bit;
            if (y >= fb.height()) break;
            const uint8_t* row = src + static_cast<size_t>(y) * stride;
            const uint8_t mask = static_cast<uint8_t>(1u << bit);
            for (int xb = 0; xb * 8 < fb_w; ++xb) {
                const uint8_t v = row[xb];
                if (!v) continue;
                const int xn = std::min(8, fb_w - xb * 8);
                for (int k = 0; k < xn; ++k) {
                    if (v & (0x80u >> k)) page_[xb * 8 + k] |= mask;
                }
            }
        }

        uint8_t* shadow = &shadow_[static_cast<size_t>(page) * w_];
        int first = 0;
        int lastx = w_ - 1;
        if (!force) {
            while (first < w_ && page_[first] == shadow[first]) ++first;
            if (first == w_) continue;
            while (lastx > first && page_[lastx] == shadow[lastx]) --lastx;
        }

        last = send_span(page, first, lastx, page_.data() + first);
        if (last != ESP_OK) break;
        std::memcpy(shadow + first, page_.data() + first, static_cast<size_t>(lastx - first + 1));
    }

    // A failed transfer leaves the panel ahead of or behind shadow_; rewrite
    // every page next time instead of trusting the diff.
    force_full_ = (last != ESP_OK);
    return last;
}

esp_err_t Ssd1306Display::set_scroll(bool on) {
    if (!dev_) return ESP_ERR_INVALID_STATE;
    if (!on) {
        const uint8_t stop[] = {0x2E};
        return cmds(stop, sizeof(stop));
    }
    // Horizontal scroll of the whole panel, one column per frame.  The
    // controller moves the GDDRAM by itself, so the CPU writes nothing while
    // the screen saver runs (writing every frame is what made it flicker).
    const uint8_t start[] = {0x2E,        // stop any previous scroll
                             0x26, 0x00,  // horizontal scroll, right
                             0x00, 0x07,  // page range 0..7
                             0x00,        // step: 1 column
                             0x04,        // frame interval
                             0x00, 0xFF,  // dummy
                             0x2F};       // start
    return cmds(start, sizeof(start));
}

esp_err_t Ssd1306Display::set_brightness(uint8_t level) {
    brightness_ = level;
    const uint8_t c[] = {0x81, level};
    return cmds(c, sizeof(c));
}

esp_err_t Ssd1306Display::set_power(bool on) {
    on_ = on;
    return cmd(on ? 0xAF : 0xAE);
}

}  // namespace vtg
