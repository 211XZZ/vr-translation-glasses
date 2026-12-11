#include "vtg/board.h"

#include "sdkconfig.h"

namespace vtg {
namespace {

constexpr BoardPins kPins = {
    CONFIG_VTG_PIN_I2C_SDA,
    CONFIG_VTG_PIN_I2C_SCL,
    CONFIG_VTG_PIN_OLED_RST,
    CONFIG_VTG_PIN_MIC_BCLK,
    CONFIG_VTG_PIN_MIC_WS,
    CONFIG_VTG_PIN_MIC_DIN,
    CONFIG_VTG_PIN_BUTTON,
    CONFIG_VTG_PIN_BATT_ADC,
    CONFIG_VTG_PIN_BRIDGE_TX,
    CONFIG_VTG_PIN_BRIDGE_RX,
    CONFIG_VTG_PIN_BRIDGE_EN,
    CONFIG_VTG_PIN_LED,
};

}  // namespace

const BoardPins& board_pins() { return kPins; }

const char* board_name() {
#if defined(CONFIG_VTG_BOARD_DEVKIT)
    return "esp32s3-devkit-ssd1306";
#elif defined(CONFIG_VTG_BOARD_GLASSES)
    return "verta-glasses-bridge";
#else
    return "headless";
#endif
}

}  // namespace vtg
