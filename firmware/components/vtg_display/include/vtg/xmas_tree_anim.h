#pragma once
// Idle screensaver (alternative style): a wireframe Christmas tree spinning
// like a carousel ornament on the monochrome panel.  The cone silhouette is
// static while its longitude lines and baubles orbit the axis; back-half
// lines are dashed so the far side reads as farther away.  Runs only while
// the glasses are connected and nothing else is on screen.
//
// Depth on a 1-bit panel: front baubles are 2x2 blobs, back baubles shrink to
// single pixels and the cone's back ribs are dashed — that is the whole grey
// scale this OLED has, spent on where the eye needs it.
#include <cstdint>

#include "vtg/framebuffer.h"

namespace vtg {

class TreeAnim {
public:
    void tick(uint32_t now_ms);
    void draw(Framebuffer& fb);
    void erase(Framebuffer& fb);
    void reset();
    /// A short press while the screensaver is up switches the tree lights
    /// fully on for a couple of seconds (the old feed-the-fish easter egg).
    void feed(uint32_t now_ms);

private:
    float phase_ = 0.0f;        // carousel angle, radians
    uint32_t tick_count_ = 0;   // drives the star blink
    uint8_t lights_ticks_ = 0;  // > 0: all baubles lit solid
    uint32_t last_move_ms_ = 0;
};

}  // namespace vtg
