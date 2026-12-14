#pragma once
// Subtitle/status rendering into a 1bpp framebuffer.
//
// Layout is measured in glyph cells (ASCII 1 cell, CJK 2 cells) so wrapping
// matches the bitmap font exactly.  The newest lines are bottom-anchored: on a
// monocular HUD the user reads the last thing that was said, and old text
// scrolls up and expires.

#include <string>
#include <vector>

#include "vtg/display.h"
#include "vtg/framebuffer.h"
#include "vtg/subtitle.h"

namespace vtg {

struct RenderStyle {
    bool show_source = false;
    bool center = true;
    int margin_x = 2;
    int margin_y = 1;
};

class SubtitleRenderer {
public:
    SubtitleRenderer(const Font& font, const DisplayInfo& info, size_t max_lines,
                     bool show_source = false);

    void set_max_lines(size_t lines);
    void set_max_cells(size_t cells);
    void set_show_source(bool on) { show_source_ = on; }
    // Font for subtitles only (status/splash keep the main font).  nullptr =
    // use the main font.  Recomputes max_cells for the new cell width.
    void set_subtitle_font(const Font* f);
    size_t max_lines() const { return max_lines_; }
    int max_cells() const { return max_cells_; }
    const Font& font() const { return font_; }

    // Draws subtitles; clears the buffer first.
    void render(Framebuffer& fb, const std::vector<SubtitleEntry>& entries, uint32_t now_ms);

    // Full-screen status page (Wi-Fi, battery, firmware, ...).
    void render_status(Framebuffer& fb, const std::vector<std::string>& lines,
                       const char* title = nullptr);

    // Boot splash.
    void render_splash(Framebuffer& fb, const char* title, const char* subtitle);

private:
    void draw_centered(Framebuffer& fb, const Font& f, const std::string& line, int y);
    const Font& sub_font() const { return sub_font_ ? *sub_font_ : font_; }
    size_t fit_cells() const;

    const Font& font_;
    const Font* sub_font_ = nullptr;
    DisplayInfo info_;
    size_t max_lines_;
    size_t max_cells_;
    bool show_source_;
};

}  // namespace vtg
