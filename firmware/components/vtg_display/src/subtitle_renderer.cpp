#include "vtg/subtitle_renderer.h"

#include <algorithm>

#include "vtg/text_layout.h"
#include "vtg/utf8.h"

namespace vtg {
namespace {

bool starts_rtl(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        Rune r;
        if (!utf8_decode(s, i, r)) break;
        if (r.cp == ' ' || r.cp == '\t') {
            i += r.len;
            continue;
        }
        return is_rtl(r.cp);
    }
    return false;
}

// The single Fresnel lens and the combiner blur and vignette the panel edges
// and corners (docs/hardware.md), so subtitles stay inside an inset area.
constexpr int kSafeX = 8;
constexpr int kSafeY = 8;

}  // namespace

// One cell = an ASCII glyph plus 1 px spacing (CJK is two cells and draws
// 1 px narrower than two cells, so it always fits too).
size_t SubtitleRenderer::fit_cells() const {
    Glyph g;
    const int cell = (sub_font().glyph('M', g) ? g.width : 8) + 1;
    const int usable = std::max(cell, info_.width - 2 * kSafeX);
    return static_cast<size_t>(std::max(4, (usable + 1) / cell));
}

SubtitleRenderer::SubtitleRenderer(const Font& font, const DisplayInfo& info, size_t max_lines,
                                   bool show_source)
    : font_(font), info_(info), max_lines_(max_lines), show_source_(show_source) {
    if (max_lines_ == 0) max_lines_ = 1;
    max_cells_ = fit_cells();
}

void SubtitleRenderer::set_subtitle_font(const Font* f) {
    sub_font_ = f;
    max_cells_ = fit_cells();
}

void SubtitleRenderer::set_max_lines(size_t lines) {
    max_lines_ = std::max<size_t>(1, std::min<size_t>(lines, 6));
}

void SubtitleRenderer::set_max_cells(size_t cells) {
    max_cells_ = std::max<size_t>(4, std::min(cells, fit_cells()));
}

void SubtitleRenderer::draw_centered(Framebuffer& fb, const Font& f, const std::string& line,
                                     int y) {
    const int w = text_width(f, line);
    int x = (fb.width() - w) / 2;
    if (x < kSafeX) x = kSafeX;
    if (starts_rtl(line)) {
        x = fb.width() - kSafeX - w;
        if (x < kSafeX) x = kSafeX;
    }
    draw_text(fb, f, x, y, line);
}

void SubtitleRenderer::render(Framebuffer& fb, const std::vector<SubtitleEntry>& entries,
                              uint32_t now_ms) {
    (void)now_ms;
    fb.clear();

    LayoutOptions opt;
    opt.max_cells = max_cells_;
    opt.max_lines = 0;

    std::vector<std::string> lines;
    for (const auto& e : entries) {
        if (e.text.empty()) continue;
        if (show_source_ && !e.source_text.empty()) {
            for (auto& l : wrap_text(e.source_text, opt)) lines.push_back(std::move(l));
        }
        for (auto& l : wrap_text(e.text, opt)) lines.push_back(std::move(l));
    }

    const Font& f = sub_font();
    // 2 px leading between lines keeps small glyphs from touching.
    const int line_h = f.line_height() + (sub_font_ ? 2 : 0);
    const int safe_h = fb.height() - 2 * kSafeY;
    const size_t capacity = static_cast<size_t>(std::max(1, (safe_h + (sub_font_ ? 2 : 0)) / line_h));
    // With the small font the safe area holds more lines than the configured
    // max_lines (sized for the 16 px font); use all of it so nothing is cut.
    const size_t limit = sub_font_ ? capacity : std::min(max_lines_, capacity);
    const size_t show = std::min(limit, lines.size());
    if (show == 0) return;

    // Newest lines win, and the block is centred vertically in the safe area
    // so a short subtitle does not leave a dark band above it.
    const size_t first = lines.size() - show;
    const int total_h = static_cast<int>(show) * line_h - (sub_font_ ? 2 : 0);
    int y = kSafeY + (safe_h - total_h) / 2;
    if (y < 0) y = 0;

    for (size_t i = first; i < lines.size(); ++i) {
        const std::string& l = lines[i];
        if (l.empty()) continue;
        if (text_width(f, l) > fb.width() - 2 * kSafeX) {
            draw_text(fb, f, kSafeX, y, l, 1, static_cast<int>(max_cells_));
        } else if (starts_rtl(l)) {
            const int x = std::max(kSafeX, fb.width() - kSafeX - text_width(f, l));
            draw_text(fb, f, x, y, l);
        } else {
            draw_centered(fb, f, l, y);
        }
        y += line_h;
    }
}

void SubtitleRenderer::render_status(Framebuffer& fb, const std::vector<std::string>& lines,
                                     const char* title) {
    fb.clear();
    // Status/setup pages use the subtitle font too: with the 16 px font the
    // setup page (title + AP, Pass, Open, PIN) needs 80 px and "Pass vtg-NNNNNN"
    // is 135 px wide, so the password was clipped and the PIN never shown.
    const Font& f = sub_font();
    const int line_h = f.line_height();
    const int x = sub_font_ ? kSafeX : 3;
    int y = sub_font_ ? 2 : 0;

    if (title && *title) {
        draw_text(fb, f, x, y, title);
        fb.invert_rect(0, 0, fb.width(), y + line_h);
        y += line_h + 1;
    }

    for (const auto& l : lines) {
        if (y + line_h > fb.height()) break;
        draw_text(fb, f, x, y, l);
        y += line_h;
    }
}

void SubtitleRenderer::render_splash(Framebuffer& fb, const char* title, const char* subtitle) {
    fb.clear();
    const int title_scale = (text_width(font_, title, 2) <= fb.width() - 4) ? 2 : 1;
    const int tw = text_width(font_, title, title_scale);
    const int title_h = font_.line_height() * title_scale;
    const bool has_sub = subtitle && *subtitle;
    const int gap = has_sub ? 6 : 0;
    const int sub_h = has_sub ? font_.line_height() : 0;
    // Centre the pair, measured with the real title height: at scale 2 the
    // title is 32 px tall, so a fixed +24 offset used to overlap it.
    const int ty = std::max(0, (fb.height() - (title_h + gap + sub_h)) / 2);
    draw_text(fb, font_, std::max(2, (fb.width() - tw) / 2), ty, title, title_scale);

    if (has_sub) {
        const int sw = text_width(font_, subtitle);
        draw_text(fb, font_, std::max(2, (fb.width() - sw) / 2), ty + title_h + gap, subtitle);
    }
}

}  // namespace vtg
