#include "vtg/power.h"

#include <algorithm>

#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "sdkconfig.h"

namespace vtg {
namespace {
constexpr const char* kTag = "power";

int lipo_percent(int mv) {
    struct Point {
        int mv;
        int pct;
    };
    static const Point kCurve[] = {
        {4200, 100}, {4100, 90}, {4000, 80}, {3900, 70}, {3850, 60}, {3800, 50},
        {3750, 40},  {3700, 32}, {3650, 24}, {3600, 16}, {3500, 8},  {3400, 3},
        {3200, 0},
    };
    if (mv >= kCurve[0].mv) return 100;
    if (mv <= kCurve[sizeof(kCurve) / sizeof(kCurve[0]) - 1].mv) return 0;
    for (size_t i = 1; i < sizeof(kCurve) / sizeof(kCurve[0]); ++i) {
        if (mv >= kCurve[i].mv) {
            const auto& a = kCurve[i - 1];
            const auto& b = kCurve[i];
            const int span = a.mv - b.mv;
            const int frac = span ? (mv - b.mv) * (a.pct - b.pct) / span : 0;
            return b.pct + frac;
        }
    }
    return 0;
}
}  // namespace

esp_err_t PowerMonitor::init(const BoardPins& pins) {
    gpio_ = pins.batt_adc;
    if (gpio_ < 0) {
        ESP_LOGI(kTag, "no battery ADC configured");
        return ESP_OK;
    }

    adc_unit_t unit_id = ADC_UNIT_1;
    adc_channel_t channel = ADC_CHANNEL_0;
    esp_err_t err = adc_oneshot_io_to_channel(gpio_, &unit_id, &channel);
    if (err != ESP_OK) {
        ESP_LOGW(kTag, "GPIO %d is not an ADC pin", gpio_);
        return err;
    }

    adc_oneshot_unit_handle_t unit = nullptr;
    adc_oneshot_unit_init_cfg_t unit_cfg = {};
    unit_cfg.unit_id = unit_id;
    err = adc_oneshot_new_unit(&unit_cfg, &unit);
    if (err != ESP_OK) return err;

    adc_oneshot_chan_cfg_t chan_cfg = {};
    chan_cfg.atten = ADC_ATTEN_DB_12;
    chan_cfg.bitwidth = ADC_BITWIDTH_12;
    err = adc_oneshot_config_channel(unit, channel, &chan_cfg);
    if (err != ESP_OK) {
        adc_oneshot_del_unit(unit);
        return err;
    }

    unit_ = unit;
    channel_ = channel;
    ready_ = true;
    update();
    return ESP_OK;
}

void PowerMonitor::update() {
    if (!ready_ || !unit_) return;
    int64_t sum = 0;
    int samples = 0;
    for (int i = 0; i < 8; ++i) {
        int raw = 0;
        if (adc_oneshot_read(static_cast<adc_oneshot_unit_handle_t>(unit_),
                             static_cast<adc_channel_t>(channel_), &raw) == ESP_OK) {
            sum += raw;
            ++samples;
        }
    }
    if (!samples) return;

    const double raw = static_cast<double>(sum) / samples;
    const double pin_mv = raw * 3300.0 / 4095.0;
    const double ratio = static_cast<double>(CONFIG_VTG_BATT_RATIO_X100) / 100.0;
    mv_ = static_cast<int>(pin_mv * ratio + 0.5);
    pct_ = lipo_percent(mv_);
}

}  // namespace vtg
