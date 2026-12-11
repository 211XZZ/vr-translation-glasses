#pragma once
// Byte-oriented run-length encoding for 1bpp framebuffer tiles.
// Format: repeated [count:u8][value:u8] pairs, count 1..255.

#include <cstddef>
#include <cstdint>
#include <vector>

namespace vtg {

std::vector<uint8_t> rle_encode(const uint8_t* data, size_t len);
bool rle_decode(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len);

}  // namespace vtg
