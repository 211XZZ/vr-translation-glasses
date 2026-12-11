#include "bridge_display.h"

#include <algorithm>

#include "driver/gpio.h"
#include "esp_log.h"
#include "vtg/utf8.h"

namespace vtg {
namespace {
constexpr const char* kTag = "bridge";
constexpr size_t kMaxLineBytes = 120;
}  // namespace

BridgeDisplay::BridgeDisplay(int tx, int rx, int en, int baud)
    : tx_(tx), rx_(rx), en_(en), baud_(baud) {}

BridgeDisplay::~BridgeDisplay() { uart_driver_delete(port_); }

esp_err_t BridgeDisplay::init() {
    if (tx_ < 0) {
        ESP_LOGE(kTag, "bridge TX pin not configured");
        return ESP_ERR_INVALID_ARG;
    }

    if (en_ >= 0) {
        gpio_config_t io = {};
        io.pin_bit_mask = 1ULL << en_;
        io.mode = GPIO_MODE_OUTPUT;
        gpio_config(&io);
        gpio_set_level(static_cast<gpio_num_t>(en_), 1);
    }

    uart_config_t cfg = {};
    cfg.baud_rate = baud_;
    cfg.data_bits = UART_DATA_8_BITS;
    cfg.parity = UART_PARITY_DISABLE;
    cfg.stop_bits = UART_STOP_BITS_1;
    cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    cfg.source_clk = UART_SCLK_DEFAULT;

    esp_err_t err = uart_driver_install(port_, 1024, 0, 0, nullptr, 0);
    if (err != ESP_OK) return err;
    err = uart_param_config(port_, &cfg);
    if (err != ESP_OK) return err;
    err = uart_set_pin(port_, tx_, rx_ >= 0 ? rx_ : UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE,
                       UART_PIN_NO_CHANGE);
    if (err != ESP_OK) return err;

    ESP_LOGI(kTag, "ready tx=%d rx=%d baud=%d", tx_, rx_, baud_);
    return send("POWER 1\n");
}

DisplayInfo BridgeDisplay::info() const {
    DisplayInfo i;
    i.width = 0;
    i.height = 0;
    i.max_lines = 4;
    i.bitmap = false;
    i.name = "uart-bridge";
    return i;
}

esp_err_t BridgeDisplay::send(const std::string& s) {
    if (s.empty()) return ESP_OK;
    const int written = uart_write_bytes(port_, s.data(), s.size());
    return written == static_cast<int>(s.size()) ? ESP_OK : ESP_FAIL;
}

esp_err_t BridgeDisplay::show_bitmap(const Framebuffer& fb) {
    (void)fb;
    return ESP_ERR_NOT_SUPPORTED;
}

esp_err_t BridgeDisplay::show_lines(const std::vector<std::string>& lines) {
    if (!on_) return ESP_OK;

    std::string out = "CLR\n";
    const size_t start = lines.size() > 6 ? lines.size() - 6 : 0;
    for (size_t i = start; i < lines.size(); ++i) {
        std::string line = utf8_truncate_cells(lines[i], 60);
        // The bridge is line-oriented: no embedded newlines/CRs.
        for (char& c : line) {
            if (c == '\n' || c == '\r') c = ' ';
        }
        out += "L ";
        out += line;
        out += "\n";
    }
    out += "SHOW\n";
    return send(out);
}

esp_err_t BridgeDisplay::set_brightness(uint8_t level) {
    return send("BRIGHT " + std::to_string(level) + "\n");
}

esp_err_t BridgeDisplay::set_power(bool on) {
    on_ = on;
    return send(on ? "POWER 1\n" : "POWER 0\n");
}

}  // namespace vtg
