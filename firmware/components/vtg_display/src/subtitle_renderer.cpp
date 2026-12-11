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

}  // namespace

SubtitleRenderer::SubtitleRenderer(const Font& font, const DisplayInfo& info, size_t max_lines,
                                   bool show_source)
    : font_(font), info_(info), max_lines_(max_lines), show_source_(show_source) {
    if (max_lines_ == 0) max_lines_ = 1;
    const int usable = std::max(8, info.width - 2 * 2);
    max_cells_ = static_cast<size_t>(std::max(4, usable / 8));
}

void SubtitleRenderer::set_max_lines(size_t lines) {
    max_lines_ = std::max<size_t>(1, std::min<size_t>(lines, 6));
}

void SubtitleRenderer::set_max_cells(size_t cells) {
    max_cells_ = std::max<size_t>(4, std::min<size_t>(cells, 64));
}

void SubtitleRenderer::draw_centered(Framebuffer& fb, const std::string& line, int y) {
    const int w = text_width(font_, line);
    int x = (fb.width() - w) / 2;
    if (x < 2) x = 2;
    if (starts_rtl(line)) {
        x = fb.width() - 2 - w;
        if (x < 2) x = 2;
    }
    draw_text(fb, font_, x, y, line);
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

    const int line_h = font_.line_height();
    const size_t capacity = static_cast<size_t>(std::max(1, fb.height() / line_h));
    const size_t show = std::min(max_lines_, std::min(capacity, lines.size()));
    if (show == 0) return;

    const size_t first = lines.size() - show;
    const int total_h = static_cast<int>(show) * line_h;
    int y = fb.height() - total_h - 1;
    if (y < 0) y = 0;

    for (size_t i = first; i < lines.size(); ++i) {
        const std::string& l = lines[i];
        if (l.empty()) continue;
        if (text_width(font_, l) > fb.width() - 4) {
            draw_text(fb, font_, 2, y, l, 1, static_cast<int>(max_cells_));
        } else if (starts_rtl(l)) {
            const int x = std::max(2, fb.width() - 2 - text_width(font_, l));
            draw_text(fb, font_, x, y, l);
        } else {
            draw_centered(fb, l, y);
        }
        y += line_h;
    }
}

void SubtitleRenderer::render_status(Framebuffer& fb, const std::vector<std::string>& lines,
                                     const char* title) {
    fb.clear();
    const int line_h = font_.line_height();
    int y = 0;

    if (title && *title) {
        draw_text(fb, font_, 3, 0, title, 1, static_cast<int>(max_cells_ + 2));
        fb.invert_rect(0, 0, fb.width(), line_h);
        y = line_h;
    }

    for (const auto& l : lines) {
        if (y + line_h > fb.height()) break;
        draw_text(fb, font_, 3, y, l, 1, static_cast<int>(max_cells_ + 2));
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
