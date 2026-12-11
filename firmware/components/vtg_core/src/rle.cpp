#include "vtg/rle.h"

namespace vtg {

std::vector<uint8_t> rle_encode(const uint8_t* data, size_t len) {
    std::vector<uint8_t> out;
    out.reserve(len / 2 + 2);
    size_t i = 0;
    while (i < len) {
        const uint8_t v = data[i];
        size_t run = 1;
        while (i + run < len && data[i + run] == v && run < 255) ++run;
        out.push_back(static_cast<uint8_t>(run));
        out.push_back(v);
        i += run;
    }
    return out;
}

bool rle_decode(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len) {
    if (in_len % 2 != 0) return false;
    size_t o = 0;
    for (size_t i = 0; i < in_len; i += 2) {
        const size_t count = in[i];
        if (count == 0 || o + count > out_len) return false;
        for (size_t k = 0; k < count; ++k) out[o + k] = in[i + 1];
        o += count;
    }
    return o == out_len;
}

}  // namespace vtg
