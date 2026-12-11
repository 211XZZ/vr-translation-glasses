#pragma once
// C interface to the baked-in Unifont subset.  Kept separate from the C++
// font class so the generated .c file can include it from C.

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t codepoint;
    uint16_t slot;  // index into vtg_font_cjk_pool, 32 bytes per glyph
} VtgCjkEntry;

// ASCII 0x20..0x7E, 8x16, 1 byte per row.
extern const uint8_t vtg_font_ascii_data[95 * 16];

// Sorted by codepoint; ~3.7k common Chinese glyphs (GB2312 level 1).
extern const VtgCjkEntry vtg_font_cjk_index[];
extern const uint16_t vtg_font_cjk_count;
extern const uint8_t vtg_font_cjk_pool[];

#ifdef __cplusplus
}
#endif
