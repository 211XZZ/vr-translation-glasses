#include "vtg/audio_capture.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "driver/i2s_std.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace vtg {
namespace {
constexpr const char* kTag = "mic";
constexpr int kBlockFrames = 256;
constexpr uint16_t kVadThreshold = 700;  // RMS of int16 samples
constexpr uint32_t kVadHoldMs = 400;

uint32_t now_ms() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }

int16_t to_s16(int32_t raw, int shift) {
    int32_t v = raw >> shift;
    if (v > 32767) v = 32767;
    if (v < -32768) v = -32768;
    return static_cast<int16_t>(v);
}

}  // namespace

AudioCapture::AudioCapture(const BoardPins& pins, int sample_rate, int gain_shift)
    : pins_(pins), sample_rate_(sample_rate), gain_shift_(gain_shift) {}

AudioCapture::~AudioCapture() {
    running_ = false;
    if (task_) {
        vTaskDelay(pdMS_TO_TICKS(250));
        task_ = nullptr;
    }
    if (rx_) {
        auto handle = static_cast<i2s_chan_handle_t>(rx_);
        i2s_channel_disable(handle);
        i2s_del_channel(handle);
        rx_ = nullptr;
    }
}

esp_err_t AudioCapture::start() {
    if (pins_.mic_bclk < 0 || pins_.mic_ws < 0 || pins_.mic_din < 0) {
        ESP_LOGW(kTag, "mic pins not configured");
        return ESP_ERR_INVALID_ARG;
    }

    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_desc_num = 6;
    chan.dma_frame_num = 240;
    i2s_chan_handle_t rx = nullptr;
    esp_err_t err = i2s_new_channel(&chan, nullptr, &rx);
    if (err != ESP_OK) return err;

    i2s_std_config_t cfg = {};
    cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(static_cast<uint32_t>(sample_rate_));
    cfg.slot_cfg = I2S_STD_MSB_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
    cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    cfg.gpio_cfg.bclk = static_cast<gpio_num_t>(pins_.mic_bclk);
    cfg.gpio_cfg.ws = static_cast<gpio_num_t>(pins_.mic_ws);
    cfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
    cfg.gpio_cfg.din = static_cast<gpio_num_t>(pins_.mic_din);

    err = i2s_channel_init_std_mode(rx, &cfg);
    if (err == ESP_OK) err = i2s_channel_enable(rx);
    if (err != ESP_OK) {
        i2s_del_channel(rx);
        return err;
    }
    rx_ = rx;

    running_ = true;
    if (xTaskCreate(&AudioCapture::task_entry, "mic", 4096, this, 6, &task_) != pdPASS) {
        running_ = false;
        return ESP_ERR_NO_MEM;
    }
    ESP_LOGI(kTag, "capture %d Hz, shift=%d, bclk=%d ws=%d din=%d", sample_rate_, gain_shift_,
             pins_.mic_bclk, pins_.mic_ws, pins_.mic_din);
    return ESP_OK;
}

void AudioCapture::task_entry(void* arg) {
    static_cast<AudioCapture*>(arg)->task();
    vTaskDelete(nullptr);
}

void AudioCapture::task() {
    int32_t raw[kBlockFrames];
    int16_t pcm[kBlockFrames];
    uint32_t last_voice = 0;

    while (running_) {
        size_t bytes = 0;
        const esp_err_t err = i2s_channel_read(static_cast<i2s_chan_handle_t>(rx_), raw,
                                               sizeof(raw), &bytes, pdMS_TO_TICKS(200));
        if (err != ESP_OK || bytes == 0) continue;

        const size_t n = bytes / sizeof(int32_t);
        int64_t energy = 0;
        for (size_t i = 0; i < n; ++i) {
            pcm[i] = to_s16(raw[i], gain_shift_);
            const int32_t v = pcm[i];
            energy += static_cast<int64_t>(v) * v;
        }
        ring_.write(pcm, n);

        const uint32_t rms = static_cast<uint32_t>(std::sqrt(static_cast<double>(energy) /
                                                             static_cast<double>(n)));
        frames_.fetch_add(static_cast<uint32_t>(n));
        rms_.store(static_cast<uint16_t>(std::min<uint32_t>(rms, 65535)));

        const uint32_t now = now_ms();
        if (rms >= kVadThreshold) last_voice = now;
        voice_.store(last_voice != 0 && (now - last_voice) < kVadHoldMs);
    }
}

size_t AudioCapture::read(int16_t* dst, size_t samples, uint32_t timeout_ms) {
    const TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(timeout_ms);
    size_t total = 0;
    while (total < samples) {
        const size_t n = ring_.read(dst + total, samples - total);
        total += n;
        if (total >= samples) break;
        if (xTaskGetTickCount() > deadline) break;
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    return total;
}

AudioStats AudioCapture::stats() const {
    AudioStats s;
    s.frames = frames_.load();
    s.rms = rms_.load();
    s.voice = voice_.load();
    return s;
}

}  // namespace vtg
