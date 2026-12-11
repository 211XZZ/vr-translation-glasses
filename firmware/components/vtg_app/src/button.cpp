#include "button.h"

#include "driver/gpio.h"

namespace vtg {

void Button::init(int gpio) {
    gpio_ = gpio;
    if (gpio_ < 0) return;
    gpio_config_t io = {};
    io.pin_bit_mask = 1ULL << gpio_;
    io.mode = GPIO_MODE_INPUT;
    io.pull_up_en = GPIO_PULLUP_ENABLE;
    io.pull_down_en = GPIO_PULLDOWN_DISABLE;
    io.intr_type = GPIO_INTR_DISABLE;
    gpio_config(&io);
}

Button::Event Button::poll(uint32_t now_ms) {
    if (gpio_ < 0) return Event::None;

    const bool down = gpio_get_level(static_cast<gpio_num_t>(gpio_)) == 0;
    if (down && !down_) {
        down_ = true;
        long_fired_ = false;
        down_at_ = now_ms;
        return Event::None;
    }
    if (down && down_ && !long_fired_ && (now_ms - down_at_) >= 1200) {
        long_fired_ = true;
        return Event::LongPress;
    }
    if (!down && down_) {
        down_ = false;
        const uint32_t held = now_ms - down_at_;
        if (!long_fired_ && held >= 30) return Event::ShortPress;
    }
    return Event::None;
}

}  // namespace vtg
