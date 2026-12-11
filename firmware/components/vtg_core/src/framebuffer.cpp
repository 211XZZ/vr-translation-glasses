#include "vtg/framebuffer.h"

#include <algorithm>

#include "vtg/utf8.h"

namespace vtg {

void Framebuffer::resize(int width, int height) {
    w_ = std::max(0, width);
    h_ = std::max(0, height);
    stride_ = (w_ + 7) / 8;
    fb_.assign(static_cast<size_t>(stride_) * static_cast<size_t>(h_), 0);
}

void Framebuffer::clear(bool on) {
    std::fill(fb_.begin(), fb_.end(), on ? 0xFF : 0x00);
}

void Framebuffer::set_pixel(int x, int y, bool on) {
    if (x < 0 || y < 0 || x >= w_ || y >= h_) return;
    uint8_t& b = fb_[static_cast<size_t>(y) * stride_ + x / 8];
    const uint8_t mask = static_cast<uint8_t>(0x80 >> (x % 8));
    if (on) {
        b |= mask;
    } else {
        b &= static_cast<uint8_t>(~mask);
    }
}

bool Framebuffer::pixel(int x, int y) const {
    if (x < 0 || y < 0 || x >= w_ || y >= h_) return false;
    const uint8_t b = fb_[static_cast<size_t>(y) * stride_ + x / 8];
    return (b & (0x80 >> (x % 8))) != 0;
}

void Framebuffer::fill_rect(int x, int y, int w, int h, bool on) {
    if (w <= 0 || h <= 0) return;
    const int x0 = std::max(0, x), y0 = std::max(0, y);
    const int x1 = std::min(w_, x + w), y1 = std::min(h_, y + h);
    if (x0 >= x1 || y0 >= y1) return;

    const uint8_t first_mask = static_cast<uint8_t>(0xFF >> (x0 % 8));
    const int last_bit = (x1 - 1) % 8;
    const uint8_t last_mask = static_cast<uint8_t>(0xFF << (7 - last_bit));

    for (int row = y0; row < y1; ++row) {
        uint8_t* p = &fb_[static_cast<size_t>(row) * stride_];
        const int b0 = x0 / 8;
        const int b1 = (x1 - 1) / 8;
        if (b0 == b1) {
            const uint8_t mask = static_cast<uint8_t>(first_mask & last_mask);
            if (on) {
                p[b0] |= mask;
            } else {
                p[b0] &= static_cast<uint8_t>(~mask);
            }
            continue;
        }
        if (on) {
            p[b0] |= first_mask;
            p[b1] |= last_mask;
        } else {
            p[b0] &= static_cast<uint8_t>(~first_mask);
            p[b1] &= static_cast<uint8_t>(~last_mask);
        }
        for (int b = b0 + 1; b < b1; ++b) p[b] = on ? 0xFF : 0x00;
    }
}

void Framebuffer::invert_rect(int x, int y, int w, int h) {
    if (w <= 0 || h <= 0) return;
    const int x0 = std::max(0, x), y0 = std::max(0, y);
    const int x1 = std::min(w_, x + w), y1 = std::min(h_, y + h);
    for (int row = y0; row < y1; ++row) {
        for (int col = x0; col < x1; ++col) {
            auto& b = fb_[static_cast<size_t>(row) * stride_ + col / 8];
            b ^= static_cast<uint8_t>(0x80 >> (col % 8));
        }
    }
}

void Framebuffer::blit(int x, int y, int w, int h, const uint8_t* src, size_t src_stride) {
    if (!src || w <= 0 || h <= 0) return;
    for (int row = 0; row < h; ++row) {
        const int dy = y + row;
        if (dy < 0 || dy >= h_) continue;
        for (int col = 0; col < w; ++col) {
            const uint8_t bit = src[static_cast<size_t>(row) * src_stride + col / 8];
            if (bit & (0x80 >> (col % 8))) set_pixel(x + col, dy, true);
        }
    }
}

void Framebuffer::fill_pattern(int x, int y, int w, int h, uint8_t pattern) {
    for (int row = 0; row < h; ++row) {
        for (int col = 0; col < w; ++col) {
            const bool on = (pattern >> (col % 8)) & 1;
            set_pixel(x + col, y + row, on);
        }
    }
}

int text_width(const Font& font, std::string_view text, int scale) {
    if (scale < 1) scale = 1;
    int width = 0;
    for (size_t i = 0; i < text.size();) {
        Rune r;
        if (!utf8_decode(text, i, r)) {
            ++i;
            continue;
        }
        i += r.len;
        Glyph g;
        if (!font.glyph(r.cp, g) && !font.glyph('?', g)) continue;
        width += (g.width + 1) * scale;
    }
    return width;
}

int draw_text(Framebuffer& fb, const Font& font, int x, int y, std::string_view text, int scale,
              int max_cells) {
    if (scale < 1) scale = 1;
    int pen = x;
    int cells = 0;
    for (size_t i = 0; i < text.size();) {
        Rune r;
        if (!utf8_decode(text, i, r)) {
            ++i;
            continue;
        }
        i += r.len;
        if (max_cells && cells >= max_cells) break;

        Glyph g;
        if (!font.glyph(r.cp, g)) {
            if (!font.glyph('?', g)) continue;
        }
        const int gstride = (g.width + 7) / 8;
        for (int row = 0; row < g.height; ++row) {
            for (int col = 0; col < g.width; ++col) {
                const uint8_t bits = g.rows[row * gstride + col / 8];
                if (!(bits & (0x80 >> (col % 8)))) continue;
                if (scale == 1) {
                    fb.set_pixel(pen + col, y + row, true);
                } else {
                    fb.fill_rect(pen + col * scale, y + row * scale, scale, scale, true);
                }
            }
        }
        pen += (g.width + 1) * scale;
        ++cells;
    }
    return pen - x;
}

}  // namespace vtg
