#pragma once
// I2S MEMS microphone capture (INMP441 / SPH0645 / ICS-43434).
//
// The mic is a 24-bit device in a 32-bit I2S slot.  We shift to signed 16-bit
// (with optional gain), push into a lock-free ring, and compute a cheap RMS
// plus a hold-based voice activity flag.  Uplink is intentionally *not* done
// here: the app decides whether glasses-mic mode is active.

#include <atomic>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "vtg/board.h"
#include "vtg/ring_buffer.h"

namespace vtg {

struct AudioStats {
    uint32_t frames = 0;
    uint16_t rms = 0;
    bool voice = false;
};

class AudioCapture {
public:
    AudioCapture(const BoardPins& pins, int sample_rate, int gain_shift);
    ~AudioCapture();

    esp_err_t start();
    size_t read(int16_t* dst, size_t samples, uint32_t timeout_ms);
    AudioStats stats() const;
    size_t buffered() const { return ring_.readable(); }

private:
    static void task_entry(void* arg);
    void task();

    BoardPins pins_;
    int sample_rate_;
    int gain_shift_;
    void* rx_ = nullptr;  // i2s_chan_handle_t
    TaskHandle_t task_ = nullptr;
    volatile bool running_ = false;
    SpscRing<int16_t, 16384> ring_;
    std::atomic<uint32_t> frames_{0};
    std::atomic<uint16_t> rms_{0};
    std::atomic<bool> voice_{false};
};

}  // namespace vtg
