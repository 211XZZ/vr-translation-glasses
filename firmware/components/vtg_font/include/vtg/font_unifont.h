#pragma once
// Unifont-backed bitmap font for the HUD (ASCII 8x16 + CJK 16x16).

#include "vtg/font_unifont_data.h"
#include "vtg/framebuffer.h"

namespace vtg {

class UnifontFont final : public Font {
public:
    bool glyph(uint32_t cp, Glyph& out) const override;
    int line_height() const override { return 16; }
};

}  // namespace vtg
