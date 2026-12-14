#include "vtg/font_half.h"

#include <algorithm>
#include <cstring>

namespace vtg {

bool ScaledFont::glyph(uint32_t cp, Glyph& out) const {
    Glyph src;
    if (!base_.glyph(cp, src)) return false;
    if (num_ <= 0 || den_ <= 0 || num_ > den_) return false;

    const int w = (src.width * num_ + den_ - 1) / den_;
    const int h = (src.height * num_ + den_ - 1) / den_;
    const int sstride = (src.width + 7) / 8;
    const int dstride = (w + 7) / 8;
    if (w > 16 || h * dstride > static_cast<int>(sizeof(buf_))) return false;
    std::memset(buf_, 0, sizeof(buf_));

    auto src_on = [&](int x, int y) -> int {
        if (x >= src.width || y >= src.height) return 0;
        return (src.rows[y * sstride + x / 8] & (0x80 >> (x % 8))) ? 1 : 0;
    };

    for (int y = 0; y < h; ++y) {
        const int y0 = y * den_ / num_;
        const int y1 = std::max(y0 + 1, (y + 1) * den_ / num_);
        for (int x = 0; x < w; ++x) {
            const int x0 = x * den_ / num_;
            const int x1 = std::max(x0 + 1, (x + 1) * den_ / num_);
            int n = 0;
            for (int sy = y0; sy < y1; ++sy)
                for (int sx = x0; sx < x1; ++sx) n += src_on(sx, sy);
            if (n >= min_on_) buf_[y * dstride + x / 8] |= static_cast<uint8_t>(0x80 >> (x % 8));
        }
    }

    out.width = static_cast<uint8_t>(w);
    out.height = static_cast<uint8_t>(h);
    out.rows = buf_;
    return true;
}

}  // namespace vtg
