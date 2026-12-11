#pragma once
// Greedy line breaking for a fixed-width cell grid.
//
// Latin text wraps on word boundaries, CJK wraps between characters, and a
// word wider than the line is hard-split at a code-point boundary.  Explicit
// '\n' always starts a new line.  The function returns *all* lines; callers
// that only have room for N lines take the last N (subtitles are
// bottom-anchored) and ask for the truncation flag.

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace vtg {

struct LayoutOptions {
    size_t max_cells = 16;   // characters per line
    size_t max_lines = 0;    // 0 = unlimited
    bool ellipsis = true;    // add U+2026 to the last line when clipping
};

std::vector<std::string> wrap_text(std::string_view text, const LayoutOptions& opt,
                                   bool* truncated = nullptr);

// Append/replace the final cell with an ellipsis so `line` fits max_cells.
std::string ellipsize(std::string_view line, size_t max_cells);

}  // namespace vtg
