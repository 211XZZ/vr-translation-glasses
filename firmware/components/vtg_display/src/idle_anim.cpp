#include "vtg/idle_anim.h"

#include <cmath>
#include <cstdlib>

#include "vtg/fish_sprite.h"

namespace vtg {
namespace {
constexpr uint32_t kMoveIntervalMs = 400;
constexpr uint32_t kBubbleIntervalMs = 1600;
constexpr uint32_t kBubbleRiseMs = 220;
}  // namespace

void IdleAnim::reset() {
    x_ = 40;
    y_ = 32;
    dir_ = 1;
    tail_ = 0;
    angle_ = 0.0f;
    speed_ = 1.6f;
    last_move_ms_ = 0;
    last_bubble_ms_ = 0;
    prev_x_ = -1;
    prev_w_ = 0;
    food_alive_ = false;
    for (auto& b : bubbles_) b.alive = false;
}

void IdleAnim::feed(uint32_t now_ms) {
    (void)now_ms;
    food_alive_ = true;
    food_x_ = 12 + rand() % 100;
    food_y_ = 8;
    food_tick_ = 0;
}

void IdleAnim::tick(uint32_t now_ms) {
    if (last_move_ms_ == 0) {
        last_move_ms_ = now_ms;
        last_bubble_ms_ = now_ms;
        return;
    }
    if (now_ms - last_move_ms_ < kMoveIntervalMs) return;
    last_move_ms_ = now_ms;
    tail_ ^= 1;

    if (food_alive_) {
        if (++food_tick_ % 2 == 0) food_y_ += 1;
        if (food_y_ > 56) food_alive_ = false;
    }

    float turn;
    if (food_alive_) {
        const float dx = static_cast<float>(food_x_ - x_);
        const float dy = static_cast<float>(food_y_ - y_);
        float diff = std::atan2(dy, dx) - angle_;
        while (diff > 3.14159f) diff -= 6.28318f;
        while (diff < -3.14159f) diff += 6.28318f;
        turn = diff > 0 ? std::min(diff, 0.45f) : std::max(diff, -0.45f);
        speed_ = 2.2f;
        if (std::fabs(dx) < 6 && std::fabs(dy) < 5) {
            food_alive_ = false;
            for (auto& b : bubbles_) {
                if (!b.alive) {
                    b.alive = true;
                    b.x = x_ + 6;
                    b.y = y_ - 4;
                    b.next_ms = now_ms + kBubbleRiseMs;
                    break;
                }
            }
        }
    } else {
        turn = static_cast<float>((rand() % 101) - 50) * 0.004f;
        speed_ = 1.6f;
    }

    if (x_ < 4) turn += 0.35f;
    if (x_ > 118 - fish::kSpriteW) turn -= 0.35f;
    angle_ += turn;
    if (angle_ > 2.6f) angle_ = 2.6f;
    if (angle_ < -2.6f) angle_ = -2.6f;

    x_ += static_cast<int>(std::lround(std::cos(angle_) * speed_ * 1.5f));
    y_ += static_cast<int>(std::lround(std::sin(angle_) * speed_ * 1.5f));
    if (x_ < 2) x_ = 2;
    if (x_ > 124 - fish::kSpriteW) x_ = 124 - fish::kSpriteW;
    if (y_ < 24) { y_ = 24; angle_ = std::fabs(angle_); }
    if (y_ > 40) { y_ = 40; angle_ = -std::fabs(angle_); }
    dir_ = std::cos(angle_) >= 0 ? 1 : -1;

    if (now_ms - last_bubble_ms_ >= kBubbleIntervalMs) {
        last_bubble_ms_ = now_ms;
        for (auto& b : bubbles_) {
            if (!b.alive) {
                b.alive = true;
                b.x = x_ + fish::kSpriteW / 2;
                b.y = y_ - 6;
                b.next_ms = now_ms + kBubbleRiseMs;
                break;
            }
        }
    }
    for (auto& b : bubbles_) {
        if (!b.alive) continue;
        if (now_ms >= b.next_ms) {
            b.next_ms = now_ms + kBubbleRiseMs;
            b.y -= 1;
            if (b.y < 2) b.alive = false;
        }
    }
}

void IdleAnim::erase(Framebuffer& fb) {
    if (prev_w_ > 0) fb.fill_rect(prev_x_ - 1, prev_y_ - 1, prev_w_ + 2, prev_h_ + 2, false);
    for (const auto& b : bubbles_) {
        if (b.alive) fb.fill_rect(b.x - 1, b.y - 1, 5, 4, false);
    }
    if (food_alive_) fb.fill_rect(food_x_ - 1, food_y_ - 1, 4, 4, false);
}

void IdleAnim::paint(Framebuffer& fb, int x) {
    const int origin_y = 32 - fish::kSpriteH / 2;
    for (int row = 0; row < fish::kSpriteH; ++row) {
        for (int col = 0; col < fish::kSpriteW; ++col) {
            if (fish::pixel(0, col, row)) fb.set_pixel(x + col, origin_y + row, true);
        }
    }
}

void IdleAnim::draw(Framebuffer& fb) {
    const int sx = dir_ > 0 ? 1 : -1;   // art faces right; mirror only for left
    const int origin_x = dir_ > 0 ? x_ : x_ + fish::kSpriteW - 1;
    const int origin_y = y_ - fish::kSpriteH / 2;
    int min_x = 999, max_x = -999, min_y = 999, max_y = -999;

    for (int row = 0; row < fish::kSpriteH; ++row) {
        for (int col = 0; col < fish::kSpriteW; ++col) {
            if (!fish::pixel(tail_, col, row)) continue;
            const int px = origin_x + sx * col;
            const int py = origin_y + row;
            fb.set_pixel(px, py, true);
            if (px < min_x) min_x = px;
            if (px > max_x) max_x = px;
            if (py < min_y) min_y = py;
            if (py > max_y) max_y = py;
        }
    }
    if (max_x >= min_x) {
        prev_x_ = min_x;
        prev_y_ = min_y;
        prev_w_ = max_x - min_x + 1;
        prev_h_ = max_y - min_y + 1;
    }

    if (food_alive_) {
        fb.set_pixel(food_x_, food_y_, true);
        fb.set_pixel(food_x_ + 1, food_y_, true);
        fb.set_pixel(food_x_, food_y_ + 1, true);
    }
    for (const auto& b : bubbles_) {
        if (!b.alive) continue;
        fb.set_pixel(b.x, b.y, true);
        fb.set_pixel(b.x + 1, b.y, true);
        fb.set_pixel(b.x, b.y + 1, true);
    }
}

}  // namespace vtg
