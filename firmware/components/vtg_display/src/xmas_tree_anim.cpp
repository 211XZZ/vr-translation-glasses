#include "vtg/xmas_tree_anim.h"

#include <cmath>

// Panel geometry and timing.  kMoveIntervalMs must stay at 400: this SSD1306
// panel flickers badly at full-frame refresh rates above ~6.7 fps, and every
// animation change is a full 128-byte page write (docs/hardware.md).
namespace {

constexpr int kPanelW = 128;
constexpr int kPanelH = 64;
constexpr uint32_t kMoveIntervalMs = 400;  // one animation tick

// Cone: apex and base ellipse (a horizontal circle seen at a slight tilt).
constexpr float kApexX = 64.0f;
constexpr float kApexY = 8.0f;
constexpr float kBaseX = 64.0f;
constexpr float kBaseY = 50.0f;
constexpr float kBaseRx = 26.0f;
constexpr float kBaseRy = 7.0f;
constexpr float kHeight = kBaseY - kApexY;  // 42 rows of tree

constexpr float kTwoPi = 6.28318f;
constexpr float kRotStep = 0.55f;  // rad/tick (~31 deg): one turn in ~4.6 s

struct Bauble {
    float h;    // height fraction up the cone, 0 = base
    float off;  // orbit phase offset, radians
};

// Four heights, two baubles each, offsets spread so the orbit never empties
// one whole side of the tree.
constexpr Bauble kBaubles[8] = {
    {0.20f, 0.4f}, {0.20f, 3.5f}, {0.42f, 1.1f}, {0.42f, 4.2f},
    {0.64f, 1.9f}, {0.64f, 4.9f}, {0.85f, 2.7f}, {0.85f, 5.6f},
};

int ipart(float v) { return static_cast<int>(std::lround(v)); }

}  // namespace

namespace vtg {

void TreeAnim::reset() {
    phase_ = 0.0f;
    tick_count_ = 0;
    lights_ticks_ = 0;
    last_move_ms_ = 0;
}

void TreeAnim::feed(uint32_t now_ms) {
    (void)now_ms;
    lights_ticks_ = 5;  // ~2 s of fully lit tree on the next ticks
}

void TreeAnim::tick(uint32_t now_ms) {
    if (last_move_ms_ == 0) {
        last_move_ms_ = now_ms;
        return;
    }
    if (now_ms - last_move_ms_ < kMoveIntervalMs) return;
    last_move_ms_ = now_ms;
    ++tick_count_;
    phase_ += kRotStep;
    if (phase_ >= kTwoPi) phase_ -= kTwoPi;
    if (lights_ticks_ > 0) --lights_ticks_;
}

void TreeAnim::erase(Framebuffer& fb) {
    // Everything the tree can ever light stays inside this one rectangle.
    fb.fill_rect(36, 4, 58, 58, false);
}

void TreeAnim::draw(Framebuffer& fb) {
    auto dot = [&](int x, int y) {
        if (x < 0 || x >= kPanelW || y < 0 || y >= kPanelH) return;
        fb.set_pixel(x, y, true);
    };

    // ---- trunk under the base ring ----
    fb.fill_rect(61, 53, 7, 7, true);

    // ---- base ring: front half solid, back half dashed ----
    for (int i = 0; i < 72; ++i) {
        const float a = i * kTwoPi / 72.0f;
        const float z = std::cos(a);  // +1 front, -1 back
        const int x = ipart(kBaseX + kBaseRx * std::sin(a));
        const int y = ipart(kBaseY + kBaseRy * std::cos(a));
        if (z > 0.0f || (i % 2) == 0) dot(x, y);
    }

    // ---- longitude ribs from apex to the ring, front solid / back dashed ----
    for (int k = 0; k < 6; ++k) {
        const float a = phase_ + static_cast<float>(k) * (kTwoPi / 6.0f);
        const float z = std::cos(a);
        const bool front = z > 0.15f;
        const bool back = z < -0.15f;
        if (!front && !back) continue;  // edge-on: hidden by the silhouette
        const float ex = kBaseX + kBaseRx * std::sin(a);
        const float ey = kBaseY + kBaseRy * std::cos(a);
        for (int i = 1; i < 44; ++i) {
            if (back && (i % 2) != 0) continue;
            const float t = i / 44.0f;
            dot(ipart(kApexX + (ex - kApexX) * t), ipart(kApexY + (ey - kApexY) * t));
        }
    }

    // ---- garland rings, front arcs only: they read as the tree tiers ----
    for (float h : {0.38f, 0.72f}) {
        const float rx = kBaseRx * (1.0f - h);
        const float ry = kBaseRy * (1.0f - h);
        const float cy = kApexY + kHeight * h;
        for (int i = 0; i < 90; ++i) {
            const float a = i * kTwoPi / 90.0f;
            if (std::cos(a) <= 0.05f) continue;  // front half of the ring
            dot(ipart(kBaseX + rx * std::sin(a)), ipart(cy + ry * std::cos(a)));
        }
    }

    // ---- baubles riding the surface as the tree turns ----
    for (const auto& b : kBaubles) {
        const float a = phase_ + b.off;
        const float z = std::cos(a);
        const float r = kBaseRx * (1.0f - b.h);
        const float ry = kBaseRy * (1.0f - b.h);
        const float cy = kApexY + kHeight * b.h;
        const int x = ipart(kBaseX + r * std::sin(a));
        const int y = ipart(cy + ry * std::cos(a));
        if (z > 0.25f || lights_ticks_ > 0) {
            dot(x, y);
            dot(x + 1, y);
            dot(x, y + 1);
            dot(x + 1, y + 1);
        } else if (z < -0.25f) {
            dot(x, y);  // behind the cone: a faint single pixel
        }
    }

    // ---- star on top, blinking slowly ----
    if (lights_ticks_ > 0 || (tick_count_ % 3) != 2) {
        dot(64, 8);
        dot(62, 8);
        dot(66, 8);
        dot(64, 6);
        dot(64, 10);
        dot(63, 7);
        dot(65, 7);
        dot(63, 9);
        dot(65, 9);
    }
}

}  // namespace vtg
