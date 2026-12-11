#pragma once
// Single-producer / single-consumer lock-free ring buffer.
// Capacity must be a power of two.  Used between the I2S capture task and the
// WebSocket uplink task (and in host tests).

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace vtg {

template <typename T, size_t Capacity>
class SpscRing {
    static_assert(Capacity >= 2, "capacity too small");
    static_assert((Capacity & (Capacity - 1)) == 0, "capacity must be a power of two");

public:
    static constexpr size_t capacity() { return Capacity; }

    size_t writable() const {
        const size_t h = head_.load(std::memory_order_relaxed);
        const size_t t = tail_.load(std::memory_order_acquire);
        return Capacity - (h - t);
    }

    size_t readable() const {
        const size_t h = head_.load(std::memory_order_acquire);
        const size_t t = tail_.load(std::memory_order_relaxed);
        return h - t;
    }

    size_t write(const T* src, size_t count) {
        if (!src || count == 0) return 0;
        const size_t h = head_.load(std::memory_order_relaxed);
        const size_t t = tail_.load(std::memory_order_acquire);
        const size_t free = Capacity - (h - t);
        if (count > free) count = free;
        const size_t idx = h & (Capacity - 1);
        const size_t first = Capacity - idx;
        if (count <= first) {
            std::memcpy(&buf_[idx], src, count * sizeof(T));
        } else {
            std::memcpy(&buf_[idx], src, first * sizeof(T));
            std::memcpy(&buf_[0], src + first, (count - first) * sizeof(T));
        }
        head_.store(h + count, std::memory_order_release);
        return count;
    }

    size_t read(T* dst, size_t count) {
        if (!dst || count == 0) return 0;
        const size_t t = tail_.load(std::memory_order_relaxed);
        const size_t h = head_.load(std::memory_order_acquire);
        const size_t avail = h - t;
        if (count > avail) count = avail;
        const size_t idx = t & (Capacity - 1);
        const size_t first = Capacity - idx;
        if (count <= first) {
            std::memcpy(dst, &buf_[idx], count * sizeof(T));
        } else {
            std::memcpy(dst, &buf_[idx], first * sizeof(T));
            std::memcpy(dst + first, &buf_[0], (count - first) * sizeof(T));
        }
        tail_.store(t + count, std::memory_order_release);
        return count;
    }

    size_t peek(T* dst, size_t count) const {
        if (!dst || count == 0) return 0;
        const size_t t = tail_.load(std::memory_order_relaxed);
        const size_t h = head_.load(std::memory_order_acquire);
        const size_t avail = h - t;
        if (count > avail) count = avail;
        const size_t idx = t & (Capacity - 1);
        const size_t first = Capacity - idx;
        if (count <= first) {
            std::memcpy(dst, &buf_[idx], count * sizeof(T));
        } else {
            std::memcpy(dst, &buf_[idx], first * sizeof(T));
            std::memcpy(dst + first, &buf_[0], (count - first) * sizeof(T));
        }
        return count;
    }

    size_t discard(size_t count) {
        const size_t t = tail_.load(std::memory_order_relaxed);
        const size_t h = head_.load(std::memory_order_acquire);
        const size_t avail = h - t;
        if (count > avail) count = avail;
        tail_.store(t + count, std::memory_order_release);
        return count;
    }

    void reset() {
        head_.store(0, std::memory_order_relaxed);
        tail_.store(0, std::memory_order_relaxed);
    }

private:
    std::array<T, Capacity> buf_{};
    std::atomic<size_t> head_{0};
    std::atomic<size_t> tail_{0};
};

}  // namespace vtg
