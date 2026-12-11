#pragma once
// 1bpp framebuffer + bitmap font drawing.  Row-major, MSB = leftmost pixel.
// Drivers convert to their native layout (SSD1306 pages, UART text, ...).

#include <cstddef>
#include <cstdint>
#include <string_view>
#include <vector>

namespace vtg {

struct Glyph {
    uint8_t width = 0;
    uint8_t height = 0;
    const uint8_t* rows = nullptr;  // ceil(width/8) bytes per row, MSB left
};

class Font {
public:
    virtual ~Font() = default;
    virtual bool glyph(uint32_t cp, Glyph& out) const = 0;
    virtual int line_height() const = 0;
};

class Framebuffer {
public:
    Framebuffer() = default;
    Framebuffer(int width, int height) { resize(width, height); }

    void resize(int width, int height);
    int width() const { return w_; }
    int height() const { return h_; }
    int stride() const { return stride_; }
    size_t size() const { return fb_.size(); }

    uint8_t* data() { return fb_.data(); }
    const uint8_t* data() const { return fb_.data(); }

    void clear(bool on = false);
    void set_pixel(int x, int y, bool on);
    bool pixel(int x, int y) const;
    void fill_rect(int x, int y, int w, int h, bool on);
    void invert_rect(int x, int y, int w, int h);

    // Copy a packed 1bpp rectangle at (x,y).
    void blit(int x, int y, int w, int h, const uint8_t* src, size_t src_stride);

    // Fill a rectangle from a vertical byte run (for test patterns).
    void fill_pattern(int x, int y, int w, int h, uint8_t pattern);

private:
    int w_ = 0;
    int h_ = 0;
    int stride_ = 0;
    std::vector<uint8_t> fb_;
};

int text_width(const Font& font, std::string_view text, int scale = 1);

// Draw one line at (x,y).  Stops after `max_cells` cells when non-zero.
// Returns the horizontal advance in pixels.
int draw_text(Framebuffer& fb, const Font& font, int x, int y, std::string_view text,
              int scale = 1, int max_cells = 0);

}  // namespace vtg
