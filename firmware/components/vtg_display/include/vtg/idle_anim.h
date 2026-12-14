#pragma once
// Idle screen saver: pure fireworks on a night sky — a shell bursts, streaks
// spread, embers sag down, then the next shell goes up somewhere else.
// Runs only while the glasses are connected and nothing else is on screen, so
// the display never looks dead between translations.
//
// Shape of the show (2.5 s cadence, 400 ms tick — see docs/hardware.md for why
// the panel must never redraw faster than that):
//   burst appears   ->  4 ticks (1.6 s) of expanding streaks
//                   ->  8 ticks (3.2 s) of embers falling
//   then the next shell goes up somewhere else on the sky
#include <cstdint>

#include "vtg/framebuffer.h"

namespace vtg {

class IdleAnim {
public:
    void tick(uint32_t now_ms);
    void draw(Framebuffer& fb);
    /// Paint a static mid-burst flash with its left edge at x (legacy hook,
    /// kept so the header's surface does not change).
    void paint(Framebuffer& fb, int x);
    void erase(Framebuffer& fb);
    void reset();
    /// A short press while the screensaver is up pops an extra shell right
    /// away (the old feed-the-fish easter egg, now fireworks style).
    void feed(uint32_t now_ms);

private:
    struct Shell {
        int x = 0;              // burst centre, 9..118
        int y = 0;              // burst centre, 12..36
        uint8_t pattern = 0;    // picks the flash frame / seed for the show
        uint8_t phase = 0;      // ticks since the burst (0..11)
        uint8_t max_phase = 12; // when phase reaches this, the shell is done
        bool alive = false;
    };

    static constexpr int kMaxShells = 2;

    void launch(Shell& s);

    Shell shells_[kMaxShells];
    uint32_t last_move_ms_ = 0;

    // Scratch rectangles from the last draw() so erase() can clear exactly
    // what we lit, even when two bursts overlap on the sky.
    struct Rect {
        int x = 0;
        int y = 0;
        int w = 0;
        int h = 0;
    };
    Rect rects_[8];
    int rect_count_ = 0;
};

}  // namespace vtg
