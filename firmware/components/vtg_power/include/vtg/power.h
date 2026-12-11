#pragma once
// Battery monitoring from a resistor divider on an ADC pin, plus a LiPo
// discharge curve.  If the pin is not configured, percent() returns -1 and
// the UI shows a dash instead of a wrong number.

#include "esp_err.h"
#include "vtg/board.h"

namespace vtg {

class PowerMonitor {
public:
    esp_err_t init(const BoardPins& pins);
    int millivolts() const { return mv_; }
    int percent() const { return pct_; }
    bool low() const { return pct_ >= 0 && pct_ <= 10; }
    bool present() const { return ready_; }

    // Call periodically (every few seconds); reads and averages the ADC.
    void update();

private:
    void* unit_ = nullptr;  // adc_oneshot_unit_handle_t
    int channel_ = -1;
    int gpio_ = -1;
    bool ready_ = false;
    int mv_ = -1;
    int pct_ = -1;
};

}  // namespace vtg
