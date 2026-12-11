#include "vtg/font_unifont.h"

namespace vtg {

bool UnifontFont::glyph(uint32_t cp, Glyph& out) const {
    if (cp >= 0x20 && cp <= 0x7E) {
        out.width = 8;
        out.height = 16;
        out.rows = vtg_font_ascii_data + (cp - 0x20) * 16;
        return true;
    }

    size_t lo = 0;
    size_t hi = vtg_font_cjk_count;
    while (lo < hi) {
        const size_t mid = (lo + hi) / 2;
        if (vtg_font_cjk_index[mid].codepoint < cp) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    if (lo < vtg_font_cjk_count && vtg_font_cjk_index[lo].codepoint == cp) {
        out.width = 16;
        out.height = 16;
        out.rows = vtg_font_cjk_pool + static_cast<size_t>(vtg_font_cjk_index[lo].slot) * 32;
        return true;
    }
    return false;
}

}  // namespace vtg
