#pragma once
// Minimal debounced button: short press = toggle status page, long press =
// clear subtitles.  Polled from the app loop (no ISR/queue complexity).

#include <cstdint>

namespace vtg {

class Button {
public:
    enum class Event { None, ShortPress, LongPress };

    void init(int gpio);
    Event poll(uint32_t now_ms);

private:
    int gpio_ = -1;
    bool down_ = false;
    bool long_fired_ = false;
    uint32_t down_at_ = 0;
};

}  // namespace vtg
