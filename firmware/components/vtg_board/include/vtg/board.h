#pragma once
// Board profiles.  All pin assignment lives here so the application and
// drivers never hard-code a GPIO.  Values come from Kconfig and can be
// overridden per board without touching driver code.

namespace vtg {

struct BoardPins {
    int i2c_sda = -1;
    int i2c_scl = -1;
    int oled_rst = -1;
    int mic_bclk = -1;
    int mic_ws = -1;
    int mic_din = -1;
    int button = -1;
    int batt_adc = -1;
    int bridge_tx = -1;
    int bridge_rx = -1;
    int bridge_en = -1;
    int led = -1;
};

const BoardPins& board_pins();
const char* board_name();

inline bool pin_valid(int gpio) { return gpio >= 0; }

}  // namespace vtg
