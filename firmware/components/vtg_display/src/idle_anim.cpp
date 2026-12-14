#include "vtg/idle_anim.h"

#include <cstdlib>

#include "vtg/firework_sprites.h"

// Panel geometry and timing.  kMoveIntervalMs must stay at 400: this SSD1306
// panel flickers badly at full-frame refresh rates above ~6.7 fps, and every
// animation change is a full 128-byte page write (docs/hardware.md).
namespace {

constexpr int kPanelW = 128;
constexpr int kPanelH = 64;
constexpr uint32_t kMoveIntervalMs = 400;  // one animation tick
constexpr uint8_t kFlashTicks = 2;         // ticks the authored flash art shows
constexpr uint8_t kBurstTicks = 4;         // flash + expanding streak lines
constexpr uint8_t kShellTicks = 12;        // burst + ember afterglow
constexpr int kMaxRects = 8;               // erase() scratch, see idle_anim.h

int rand_range(int lo, int hi) {  // inclusive on both ends
    return lo + rand() % (hi - lo + 1);
}

}  // namespace

namespace vtg {

void IdleAnim::reset() {
    for (auto& s : shells_) s.alive = false;
    last_move_ms_ = 0;
    rect_count_ = 0;
}

void IdleAnim::launch(Shell& s) {
    s.x = rand_range(9, 118);
    s.y = rand_range(12, 36);  // keeps the show centred on the 64-row panel
    s.pattern = static_cast<uint8_t>(rand() & 0xFF);
    s.phase = 0;
    s.max_phase = kShellTicks;
    s.alive = true;
}

void IdleAnim::feed(uint32_t now_ms) {
    (void)now_ms;
    // Pop an extra shell right away.  If the screensaver was off, reset() has
    // already run and shells_[0] is free; when the show is already using both
    // slots, replace the oldest shell so the press always pops something.
    for (auto& s : shells_) {
        if (s.alive) continue;
        launch(s);
        return;
    }
    launch(shells_[0]);
}

void IdleAnim::tick(uint32_t now_ms) {
    if (last_move_ms_ == 0) {
        // First tick after activation (or after a volley ended): seed one
        // shell so the sky is not empty for the coming interval.  feed() may
        // already have launched one; never overwrite a live shell.
        last_move_ms_ = now_ms;
        if (!shells_[0].alive) launch(shells_[0]);
        return;
    }
    if (now_ms - last_move_ms_ < kMoveIntervalMs) return;
    last_move_ms_ = now_ms;

    for (auto& s : shells_) {
        if (!s.alive) continue;
        if (++s.phase >= s.max_phase) {
            s.alive = false;
            continue;
        }
        // As a burst fades into embers, usually launch the next shell
        // elsewhere so the show keeps going without a dead gap.
        if (s.phase == kBurstTicks + 1 && (rand() % 3) != 0) {
            for (auto& n : shells_) {
                if (n.alive) continue;
                launch(n);
                break;
            }
        }
    }
    if (!shells_[0].alive && !shells_[1].alive) {
        // Volley done: pop the next shell right away so the sky never goes
        // fully dark between volleys.
        launch(shells_[0]);
    }
}

void IdleAnim::erase(Framebuffer& fb) {
    for (int i = 0; i < rect_count_; ++i) {
        fb.fill_rect(rects_[i].x, rects_[i].y, rects_[i].w, rects_[i].h, false);
    }
    rect_count_ = 0;
}

void IdleAnim::paint(Framebuffer& fb, int x) {
    // Legacy hook: draw the static flash art with its left edge at x.  No
    // in-tree caller anymore, kept so the class surface does not change.
    const int ox = x;
    const int oy = 14;
    for (int row = 0; row < firework::kStreakH; ++row) {
        for (int col = 0; col < firework::kStreakW; ++col) {
            if (firework::streak_pixel(0, col, row)) {
                fb.set_pixel(ox + col, oy + row, true);
            }
        }
    }
}

void IdleAnim::draw(Framebuffer& fb) {
    int used = 0;
    auto push = [&](int x, int y, int w, int h) {
        if (used >= kMaxRects) return;
        rects_[used].x = x;
        rects_[used].y = y;
        rects_[used].w = w;
        rects_[used].h = h;
        ++used;
    };

    for (auto& s : shells_) {
        if (!s.alive) continue;
        int min_x = kPanelW, max_x = -1, min_y = kPanelH, max_y = -1;
        auto dot = [&](int px, int py) {
            if (px < 0 || px >= kPanelW || py < 0 || py >= kPanelH) return;
            fb.set_pixel(px, py, true);
            if (px < min_x) min_x = px;
            if (px > max_x) max_x = px;
            if (py < min_y) min_y = py;
            if (py > max_y) max_y = py;
        };

        if (s.phase < kFlashTicks) {
            // Authored flash art, 1:1 around the burst centre; which frame
            // shows first depends on the shell's pattern bit.
            const int f = (s.phase + (s.pattern & 1)) % firework::kStreakFrames;
            for (int row = 0; row < firework::kStreakH; ++row) {
                for (int col = 0; col < firework::kStreakW; ++col) {
                    if (firework::streak_pixel(f, col, row)) {
                        dot(s.x - firework::kCentreX + col,
                            s.y - firework::kCentreY + row);
                    }
                }
            }
            dot(s.x, s.y + 4 + (kFlashTicks - 1 - s.phase));  // rocket tail
        } else if (s.phase < kBurstTicks) {
            // Streak lines expanding from the centre: straight arms every
            // tick, diagonal arms on a 2:1 slope, sparks dripping below.
            const int p = s.phase - kFlashTicks;  // 0..1
            const int r1 = 3 + 2 * p;             // straight arms: 3..5
            const int r2 = 4 + 2 * p;             // diagonal arms: 4..6
            for (int d = 1; d <= r1; ++d) {
                dot(s.x - d, s.y);
                dot(s.x + d, s.y);
                dot(s.x, s.y - d);
                dot(s.x, s.y + d);
            }
            for (int d = 1; d <= r2; ++d) {
                const int dv = d / 2 + 1;
                dot(s.x - d, s.y - dv);
                dot(s.x + d, s.y - dv);
                dot(s.x - d, s.y + dv);
                dot(s.x + d, s.y + dv);
            }
            for (int dx = -3; dx <= 3; dx += 2) dot(s.x + dx, s.y + 1 + p);
            dot(s.x, s.y - (r1 + 2));  // rocket apex trail
        } else {
            // Afterglow: embers drift outward and sag down the empty sky.
            const int t = s.phase - kBurstTicks;  // 0..7
            const int rx = 5 + t * 2;             // horizontal reach 5..19
            const int ry = 3 + t / 2;             // vertical reach 3..6
            const int fall = (t * t) / 4;         // gravity sag 0..12
            dot(s.x - rx, s.y + fall);            // wing tips
            dot(s.x + rx, s.y + fall);
            dot(s.x - (2 * rx) / 3, s.y + fall - 1);
            dot(s.x + (2 * rx) / 3, s.y + fall - 1);
            dot(s.x, s.y - ry);                   // crown
            dot(s.x, s.y + ry + fall);
        }

        if (max_x >= min_x && max_y >= min_y) {
            push(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1);
        }
    }

    rect_count_ = used;
}

}  // namespace vtg
