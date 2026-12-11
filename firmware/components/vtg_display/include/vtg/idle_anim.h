#pragma once
// Idle screen saver: a clownfish swimming on the panel, blowing bubbles and
// chasing food.  Runs only while the glasses are connected and nothing else is
// on screen, so the display never looks dead between translations.
#include <cstdint>

#include "vtg/framebuffer.h"

namespace vtg {

class IdleAnim {
public:
    void tick(uint32_t now_ms);
    void draw(Framebuffer& fb);
    /// Paint one static fish with its left edge at x (used with hardware scroll).
    void paint(Framebuffer& fb, int x);
    void erase(Framebuffer& fb);
    void reset();
    void feed(uint32_t now_ms);

private:
    struct Bubble {
        int x = 0;
        int y = 0;
        uint32_t next_ms = 0;
        bool alive = false;
    };

    static constexpr int kMaxBubbles = 3;

    int x_ = 40;
    int y_ = 32;
    int dir_ = 1;
    int tail_ = 0;
    float angle_ = 0.0f;
    float speed_ = 1.6f;
    uint32_t last_move_ms_ = 0;
    uint32_t last_bubble_ms_ = 0;
    Bubble bubbles_[kMaxBubbles];

    bool food_alive_ = false;
    int food_x_ = 64;
    int food_y_ = 8;
    uint32_t food_tick_ = 0;

    int prev_x_ = -1;
    int prev_y_ = 0;
    int prev_w_ = 0;
    int prev_h_ = 0;
};

}  // namespace vtg
