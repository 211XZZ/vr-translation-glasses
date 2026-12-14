#pragma once
// Scaled-down view of another bitmap font (num/den, e.g. 3/4 or 1/2):
// Unifont ASCII 8x16 -> 6x12 at 3/4, CJK 16x16 -> 12x12.  A target pixel
// covers a box of source pixels and is lit when at least `min_on` of them
// are lit (1 = keep every stroke).
//
// glyph() returns rows from an internal scratch buffer that stays valid until
// the next glyph() call; draw_text/text_width use each glyph immediately, and
// all rendering runs on the app task.

#include <cstdint>

#include "vtg/framebuffer.h"

namespace vtg {

class ScaledFont final : public Font {
public:
    ScaledFont(const Font& base, int num, int den, int min_on = 1)
        : base_(base), num_(num), den_(den), min_on_(min_on) {}
    bool glyph(uint32_t cp, Glyph& out) const override;
    int line_height() const override { return (base_.line_height() * num_ + den_ - 1) / den_; }

private:
    const Font& base_;
    int num_;
    int den_;
    int min_on_;
    mutable uint8_t buf_[32] = {};  // up to 16 rows x 16 px
};

}  // namespace vtg
