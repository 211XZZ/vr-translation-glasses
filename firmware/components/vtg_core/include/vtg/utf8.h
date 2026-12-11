#pragma once
// UTF-8 decoding and display-width helpers.
//
// The glasses render text on a monospaced bitmap grid, so we measure in
// "cells" (one ASCII glyph = 1 cell, one CJK glyph = 2 cells) rather than
// pixels.  All decoders are strict: malformed input is rejected instead of
// silently producing replacement characters, because corrupt frames on the
// wire should be dropped, not rendered.

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace vtg {

struct Rune {
    uint32_t cp = 0;
    uint8_t len = 0;  // bytes consumed, 1..4
};

// Decode one rune at byte offset `i`.  Returns false on invalid input
// (truncated sequence, overlong encoding, surrogate, > U+10FFFF).
bool utf8_decode(std::string_view s, size_t i, Rune& out);

// Encode one code point.  Returns the number of bytes written (0 if invalid).
size_t utf8_encode(uint32_t cp, char out[4]);

size_t utf8_length(std::string_view s);

// Terminal width in cells: 0 = combining/zero-width, 1 = narrow, 2 = wide.
int rune_cells(uint32_t cp);

size_t text_cells(std::string_view s);

// Truncate at a code-point boundary so the result occupies <= max_cells.
std::string utf8_truncate_cells(std::string_view s, size_t max_cells);

// True for Arabic/Hebrew ranges (used to pick RTL alignment later).
bool is_rtl(uint32_t cp);

// Reject strings containing control characters other than \n and \t.
bool utf8_is_printable(std::string_view s);

}  // namespace vtg
