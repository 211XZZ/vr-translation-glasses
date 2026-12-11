#include "vtg/utf8.h"

namespace vtg {
namespace {

bool is_cont(uint8_t b) { return (b & 0xC0) == 0x80; }

bool in_ranges(uint32_t cp, const uint32_t (*r)[2], size_t n) {
    size_t lo = 0, hi = n;
    while (lo < hi) {
        size_t mid = (lo + hi) / 2;
        if (cp < r[mid][0]) {
            hi = mid;
        } else if (cp > r[mid][1]) {
            lo = mid + 1;
        } else {
            return true;
        }
    }
    return false;
}

}  // namespace

bool utf8_decode(std::string_view s, size_t i, Rune& out) {
    if (i >= s.size()) return false;
    const uint8_t b0 = static_cast<uint8_t>(s[i]);
    if (b0 < 0x80) {
        out = {b0, 1};
        return true;
    }

    uint32_t cp = 0;
    size_t need = 0;
    if ((b0 & 0xE0) == 0xC0) {
        cp = b0 & 0x1F;
        need = 1;
    } else if ((b0 & 0xF0) == 0xE0) {
        cp = b0 & 0x0F;
        need = 2;
    } else if ((b0 & 0xF8) == 0xF0) {
        cp = b0 & 0x07;
        need = 3;
    } else {
        return false;
    }
    if (i + need >= s.size()) return false;
    for (size_t k = 1; k <= need; ++k) {
        const uint8_t b = static_cast<uint8_t>(s[i + k]);
        if (!is_cont(b)) return false;
        cp = (cp << 6) | (b & 0x3F);
    }

    // Reject overlong forms, surrogates and out-of-range values.
    if (need == 1 && cp < 0x80) return false;
    if (need == 2 && cp < 0x800) return false;
    if (need == 3 && cp < 0x10000) return false;
    if (cp >= 0xD800 && cp <= 0xDFFF) return false;
    if (cp > 0x10FFFF) return false;

    out = {cp, static_cast<uint8_t>(need + 1)};
    return true;
}

size_t utf8_encode(uint32_t cp, char out[4]) {
    if (cp <= 0x7F) {
        out[0] = static_cast<char>(cp);
        return 1;
    }
    if (cp <= 0x7FF) {
        out[0] = static_cast<char>(0xC0 | (cp >> 6));
        out[1] = static_cast<char>(0x80 | (cp & 0x3F));
        return 2;
    }
    if (cp >= 0xD800 && cp <= 0xDFFF) return 0;
    if (cp <= 0xFFFF) {
        out[0] = static_cast<char>(0xE0 | (cp >> 12));
        out[1] = static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out[2] = static_cast<char>(0x80 | (cp & 0x3F));
        return 3;
    }
    if (cp <= 0x10FFFF) {
        out[0] = static_cast<char>(0xF0 | (cp >> 18));
        out[1] = static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out[2] = static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out[3] = static_cast<char>(0x80 | (cp & 0x3F));
        return 4;
    }
    return 0;
}

size_t utf8_length(std::string_view s) {
    size_t n = 0;
    for (size_t i = 0; i < s.size();) {
        Rune r;
        if (!utf8_decode(s, i, r)) {
            ++i;
            ++n;
            continue;
        }
        i += r.len;
        ++n;
    }
    return n;
}

int rune_cells(uint32_t cp) {
    // Combining marks and format characters take no horizontal space.
    if (cp == 0x200B || cp == 0x200C || cp == 0x200D || cp == 0xFEFF) return 0;
    if (cp >= 0x0300 && cp <= 0x036F) return 0;
    if (cp >= 0x1AB0 && cp <= 0x1AFF) return 0;
    if (cp >= 0x20D0 && cp <= 0x20FF) return 0;

    static const uint32_t kWide[][2] = {
        {0x1100, 0x115F},   {0x2E80, 0x303E},   {0x3041, 0x33FF},
        {0x3400, 0x4DBF},   {0x4E00, 0x9FFF},   {0xA000, 0xA4CF},
        {0xA960, 0xA97F},   {0xAC00, 0xD7A3},   {0xF900, 0xFAFF},
        {0xFE10, 0xFE19},   {0xFE30, 0xFE6F},   {0xFF00, 0xFF60},
        {0xFFE0, 0xFFE6},   {0x1F300, 0x1F64F}, {0x1F900, 0x1F9FF},
        {0x1FA70, 0x1FAFF}, {0x20000, 0x3FFFD},
    };
    return in_ranges(cp, kWide, sizeof(kWide) / sizeof(kWide[0])) ? 2 : 1;
}

size_t text_cells(std::string_view s) {
    size_t cells = 0;
    for (size_t i = 0; i < s.size();) {
        Rune r;
        if (!utf8_decode(s, i, r)) {
            ++i;
            ++cells;
            continue;
        }
        i += r.len;
        cells += static_cast<size_t>(rune_cells(r.cp));
    }
    return cells;
}

std::string utf8_truncate_cells(std::string_view s, size_t max_cells) {
    size_t cells = 0;
    size_t i = 0;
    while (i < s.size()) {
        Rune r;
        if (!utf8_decode(s, i, r)) break;
        const size_t w = static_cast<size_t>(rune_cells(r.cp));
        if (cells + w > max_cells) break;
        cells += w;
        i += r.len;
    }
    return std::string(s.substr(0, i));
}

bool is_rtl(uint32_t cp) {
    return (cp >= 0x0590 && cp <= 0x05FF) ||   // Hebrew
           (cp >= 0x0600 && cp <= 0x06FF) ||   // Arabic
           (cp >= 0x0700 && cp <= 0x074F) ||   // Syriac
           (cp >= 0x0750 && cp <= 0x077F) ||   // Arabic supplement
           (cp >= 0x08A0 && cp <= 0x08FF) ||   // Arabic extended-A
           (cp >= 0xFB1D && cp <= 0xFDFF) ||   // Hebrew/Arabic presentation
           (cp >= 0xFE70 && cp <= 0xFEFF);     // Arabic presentation-B
}

bool utf8_is_printable(std::string_view s) {
    for (size_t i = 0; i < s.size();) {
        Rune r;
        if (!utf8_decode(s, i, r)) return false;
        i += r.len;
        if (r.cp == '\n' || r.cp == '\t') continue;
        if (r.cp < 0x20 || r.cp == 0x7F) return false;
    }
    return true;
}

}  // namespace vtg
