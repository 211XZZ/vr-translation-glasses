// Host-side unit tests for the hardware-independent core.
// Build: cmake -S firmware/host -B /tmp/vtg-host && cmake --build /tmp/vtg-host && ./vtg_tests

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "vtg/framebuffer.h"
#include "vtg/protocol.h"
#include "vtg/ring_buffer.h"
#include "vtg/rle.h"
#include "vtg/subtitle.h"
#include "vtg/text_layout.h"
#include "vtg/utf8.h"

namespace {

int g_checks = 0;
int g_failures = 0;

void report(bool ok, const char* expr, const char* file, int line, const std::string& detail) {
    ++g_checks;
    if (ok) return;
    ++g_failures;
    std::printf("FAIL %s:%d  %s%s%s\n", file, line, expr, detail.empty() ? "" : "  -> ",
                detail.c_str());
}

#define CHECK(expr) report((expr), #expr, __FILE__, __LINE__, "")
#define CHECK_MSG(expr, detail) report((expr), #expr, __FILE__, __LINE__, (detail))

std::string join(const std::vector<std::string>& v) {
    std::string out;
    for (const auto& s : v) {
        if (!out.empty()) out += "|";
        out += s;
    }
    return out;
}

void test_utf8() {
    vtg::Rune r;
    CHECK(vtg::utf8_decode("A", 0, r) && r.cp == 'A' && r.len == 1);
    CHECK(vtg::utf8_decode("\xC3\xA9", 0, r) && r.cp == 0xE9 && r.len == 2);
    CHECK(vtg::utf8_decode("\xE4\xBD\xA0", 0, r) && r.cp == 0x4F60 && r.len == 3);
    CHECK(vtg::utf8_decode("\xF0\x9F\x98\x80", 0, r) && r.cp == 0x1F600 && r.len == 4);

    CHECK(!vtg::utf8_decode("\x80", 0, r));
    CHECK(!vtg::utf8_decode("\xC0\x80", 0, r));            // overlong
    CHECK(!vtg::utf8_decode("\xED\xA0\x80", 0, r));        // surrogate
    CHECK(!vtg::utf8_decode("\xE4\xBD", 0, r));            // truncated
    CHECK(!vtg::utf8_decode("\xF4\x90\x80\x80", 0, r));    // > U+10FFFF

    char buf[4];
    CHECK(vtg::utf8_encode(0x4F60, buf) == 3 && std::string(buf, 3) == "\xE4\xBD\xA0");
    CHECK(vtg::utf8_encode(0xD800, buf) == 0);

    CHECK(vtg::text_cells("abc") == 3);
    CHECK(vtg::text_cells("\xE4\xBD\xA0\xE5\xA5\xBD") == 4);
    CHECK(vtg::text_cells("\xF0\x9F\x98\x80") == 2);
    CHECK(vtg::text_cells("e\xCC\x81") == 1);  // e + combining acute

    CHECK(vtg::utf8_truncate_cells("ab\xE4\xBD\xA0", 2) == "ab");
    CHECK(vtg::utf8_truncate_cells("ab\xE4\xBD\xA0", 3) == "ab");
    CHECK(vtg::utf8_truncate_cells("ab\xE4\xBD\xA0", 4) == "ab\xE4\xBD\xA0");

    CHECK(vtg::utf8_is_printable("hello\nworld"));
    CHECK(!vtg::utf8_is_printable("bad\x01"));
    CHECK(vtg::is_rtl(0x0627));
    CHECK(!vtg::is_rtl(0x0041));
}

void test_layout() {
    vtg::LayoutOptions o;
    o.max_cells = 5;
    CHECK_MSG(join(vtg::wrap_text("hello world", o)) == "hello|world",
              join(vtg::wrap_text("hello world", o)));

    o.max_cells = 4;
    CHECK_MSG(join(vtg::wrap_text("abcdefghij", o)) == "abcd|efgh|ij",
              join(vtg::wrap_text("abcdefghij", o)));

    o.max_cells = 4;
    CHECK_MSG(join(vtg::wrap_text("\xE4\xBD\xA0\xE5\xA5\xBD\xE4\xB8\x96\xE7\x95\x8C", o)) ==
                  "\xE4\xBD\xA0\xE5\xA5\xBD|\xE4\xB8\x96\xE7\x95\x8C",
              join(vtg::wrap_text("\xE4\xBD\xA0\xE5\xA5\xBD\xE4\xB8\x96\xE7\x95\x8C", o)));

    o.max_cells = 4;
    CHECK_MSG(join(vtg::wrap_text("hi \xE4\xBD\xA0\xE5\xA5\xBD", o)) == "hi|\xE4\xBD\xA0\xE5\xA5\xBD",
              join(vtg::wrap_text("hi \xE4\xBD\xA0\xE5\xA5\xBD", o)));

    o.max_cells = 10;
    CHECK_MSG(join(vtg::wrap_text("a\nb", o)) == "a|b", join(vtg::wrap_text("a\nb", o)));
    CHECK_MSG(join(vtg::wrap_text("  spaced   out  ", o)) == "spaced out",
              join(vtg::wrap_text("  spaced   out  ", o)));

    o.max_cells = 6;
    CHECK_MSG(join(vtg::wrap_text("hello, world", o)) == "hello,|world",
              join(vtg::wrap_text("hello, world", o)));

    vtg::LayoutOptions clipped;
    clipped.max_cells = 4;
    clipped.max_lines = 2;
    bool truncated = false;
    const auto lines = vtg::wrap_text("aa bb cc dd", clipped, &truncated);
    CHECK(truncated);
    CHECK_MSG(join(lines) == "aa|bb\xE2\x80\xA6", join(lines));

    CHECK(vtg::ellipsize("abcdef", 4) == "abc\xE2\x80\xA6");
    CHECK(vtg::ellipsize("ab", 4) == "ab");
}

void test_protocol() {
    vtg::Message m;
    std::string err;

    CHECK(vtg::decode_message(
        R"({"v":1,"t":"sub","id":7,"k":"partial","txt":"你好","ttl":3000})", m, &err));
    CHECK(m.type == vtg::MsgType::Subtitle && m.id == 7 && !m.is_final);
    CHECK(m.text == "\xE4\xBD\xA0\xE5\xA5\xBD" && m.ttl_ms == 3000);

    // Escapes, including a BMP escape and a surrogate pair.
    CHECK(vtg::decode_message(
        R"({"t":"sub","txt":"a\"b\\c\n\u4F60\u597D \uD83D\uDE00","k":"final"})", m, &err));
    CHECK(m.text == "a\"b\\c\n\xE4\xBD\xA0\xE5\xA5\xBD \xF0\x9F\x98\x80");
    CHECK(m.is_final);

    // Legacy plain-text UDP line.
    CHECK(vtg::decode_message("hello from the phone\n", m, &err));
    CHECK(m.type == vtg::MsgType::Subtitle && m.is_final && m.text == "hello from the phone");

    CHECK(!vtg::decode_message("", m, &err));
    CHECK(!vtg::decode_message("{", m, &err));
    CHECK(!vtg::decode_message(R"({"id":1})", m, &err));
    CHECK(!vtg::decode_message(R"({"t":"nope"})", m, &err));
    CHECK(!vtg::decode_message(R"({"t":"sub","txt":{"a":1}})", m, &err));
    CHECK(!vtg::decode_message(R"({"t":"sub","txt":""})", m, &err));
    CHECK(!vtg::decode_message(R"({"t":"sub","txt":"\uD800"})", m, &err));
    CHECK(!vtg::decode_message("bad\x01text", m, &err));

    // Config parsing + range checks.
    CHECK(vtg::decode_message(R"({"t":"cfg","brightness":180,"lines":3,"show_src":true})", m,
                              &err));
    CHECK(m.type == vtg::MsgType::Config && m.has_brightness && m.brightness == 180);
    CHECK(m.has_max_lines && m.max_lines == 3 && m.has_show_source && m.show_source);
    CHECK(!vtg::decode_message(R"({"t":"cfg","brightness":300})", m, &err));
    CHECK(!vtg::decode_message(R"({"t":"cfg","lines":0})", m, &err));

    // Advert: phone announces its own WebSocket URI.
    CHECK(vtg::decode_message(R"({"t":"advert","uri":"ws://192.168.88.24:8765/v1"})", m, &err));
    CHECK(m.type == vtg::MsgType::Advert && m.uri == "ws://192.168.88.24:8765/v1");
    CHECK(!vtg::decode_message(R"({"t":"advert"})", m, &err));                  // missing uri
    CHECK(!vtg::decode_message(R"({"t":"advert","uri":"http://x/v1"})", m, &err));  // bad scheme
    m.type = vtg::MsgType::Advert;  // the failed decode above reset m
    m.uri = "ws://192.168.88.24:8765/v1";
    CHECK(vtg::decode_message(vtg::encode_message(m), m, &err) &&
          m.uri == "ws://192.168.88.24:8765/v1");

    // Encode/decode round trip.
    vtg::Message out;
    out.type = vtg::MsgType::Subtitle;
    out.id = 42;
    out.is_final = true;
    out.text = "héllo \"世界\"";
    out.source_text = "你好";
    out.lang = "en";
    out.ttl_ms = 9000;
    const std::string line = vtg::encode_message(out);
    CHECK(vtg::decode_message(line, m, &err));
    CHECK(m.id == 42 && m.is_final && m.text == out.text && m.source_text == out.source_text);
    CHECK(m.lang == "en" && m.ttl_ms == 9000);

    vtg::Message cfg;
    cfg.type = vtg::MsgType::Config;
    cfg.has_brightness = true;
    cfg.brightness = 10;
    cfg.has_ttl = true;
    cfg.ttl = 5000;
    CHECK(vtg::decode_message(vtg::encode_message(cfg), m, &err));
    CHECK(m.brightness == 10 && m.ttl == 5000);

    // Base64.
    const uint8_t raw[] = {0x00, 0x01, 0xFE, 0xFF, 0x42};
    const std::string b64 = vtg::base64_encode(raw, sizeof(raw));
    std::vector<uint8_t> decoded;
    CHECK(vtg::base64_decode(b64, decoded));
    CHECK(decoded.size() == sizeof(raw) && std::memcmp(decoded.data(), raw, sizeof(raw)) == 0);
    CHECK(!vtg::base64_decode("abc", decoded));
    CHECK(!vtg::base64_decode("!!!!", decoded));

    // Framebuffer tile round trip (16x8 = 16 bytes).
    std::vector<uint8_t> tile(16);
    for (size_t i = 0; i < tile.size(); ++i) tile[i] = static_cast<uint8_t>(i * 17);
    std::vector<uint8_t> rle = vtg::rle_encode(tile.data(), tile.size());
    vtg::Message fb;
    fb.type = vtg::MsgType::Frame;
    fb.fx = 8;
    fb.fy = 16;
    fb.fw = 16;
    fb.fh = 8;
    fb.frame_rle = rle;
    CHECK(vtg::decode_message(vtg::encode_message(fb), m, &err));
    CHECK(m.type == vtg::MsgType::Frame && m.fx == 8 && m.fy == 16 && m.fw == 16 && m.fh == 8);
    std::vector<uint8_t> back(tile.size());
    CHECK(vtg::rle_decode(m.frame_rle.data(), m.frame_rle.size(), back.data(), back.size()));
    CHECK(back == tile);
}

void test_subtitle() {
    vtg::SubtitleModel model;
    model.on_partial(1, "helo", "", 100);
    CHECK(model.size() == 1);
    model.on_partial(1, "hello", "", 200);
    CHECK(model.size() == 1);
    auto vis = model.visible(200);
    CHECK(vis.size() == 1 && vis[0].text == "hello" && vis[0].kind == vtg::SubtitleKind::Partial);

    model.on_final(1, "hello world", "你好世界", 0, 300);
    vis = model.visible(300);
    CHECK(vis.size() == 1 && vis[0].text == "hello world");
    CHECK(vis[0].kind == vtg::SubtitleKind::Final && vis[0].source_text == "你好世界");
    CHECK(vis[0].ttl_ms == 8000);

    model.on_final(2, "second", "", 1000, 400);
    CHECK(model.visible(400).size() == 2);
    model.tick(400 + 1001);
    vis = model.visible(1401);
    CHECK(vis.size() == 1 && vis[0].text == "hello world");
    model.tick(300 + 8001);
    CHECK(model.empty(300 + 8001));

    vtg::SubtitleOptions opt;
    opt.history = 2;
    vtg::SubtitleModel small(opt);
    small.on_final(1, "a", "", 60000, 0);
    small.on_final(2, "b", "", 60000, 1);
    small.on_final(3, "c", "", 60000, 2);
    CHECK(small.size() == 2);
    const auto last = small.visible(3);
    CHECK(last.size() == 2 && last[0].text == "b" && last[1].text == "c");

    const uint32_t rev = small.revision();
    small.clear();
    CHECK(small.size() == 0 && small.revision() != rev);
}

// 8x8 font where every glyph is a single horizontal line at the bottom.
class FakeFont : public vtg::Font {
public:
    bool glyph(uint32_t, vtg::Glyph& out) const override {
        static const uint8_t rows[8] = {0, 0, 0, 0, 0, 0, 0, 0xFF};
        out = {8, 8, rows};
        return true;
    }
    int line_height() const override { return 8; }
};

void test_framebuffer() {
    vtg::Framebuffer fb(20, 10);
    CHECK(fb.stride() == 3);
    fb.set_pixel(0, 0, true);
    fb.set_pixel(19, 9, true);
    CHECK(fb.pixel(0, 0) && fb.pixel(19, 9));
    CHECK(!fb.pixel(-1, 0) && !fb.pixel(20, 0));
    fb.set_pixel(0, 0, false);
    CHECK(!fb.pixel(0, 0));

    fb.clear();
    fb.fill_rect(3, 2, 10, 3, true);
    CHECK(fb.pixel(3, 2) && fb.pixel(12, 4));
    CHECK(!fb.pixel(2, 2) && !fb.pixel(13, 4) && !fb.pixel(3, 5));

    fb.invert_rect(0, 0, 4, 1);
    CHECK(fb.pixel(0, 0) && fb.pixel(3, 0));

    const uint8_t src[2] = {0b10101010, 0b11000000};
    fb.clear();
    fb.blit(1, 1, 10, 1, src, 2);
    CHECK(fb.pixel(1, 1) && !fb.pixel(2, 1) && fb.pixel(9, 1));

    FakeFont font;
    fb.resize(64, 16);
    fb.clear();
    CHECK(vtg::text_width(font, "AB") == 18);
    CHECK(vtg::draw_text(fb, font, 0, 0, "AB") == 18);
    CHECK(fb.pixel(0, 7) && fb.pixel(7, 7) && fb.pixel(9, 7) && fb.pixel(16, 7));
    CHECK(!fb.pixel(0, 6));
}

void test_ring() {
    vtg::SpscRing<int16_t, 8> ring;
    int16_t in[16] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16};
    int16_t out[8] = {0};

    CHECK(ring.write(in, 5) == 5);
    CHECK(ring.readable() == 5 && ring.writable() == 3);
    CHECK(ring.read(out, 3) == 3 && out[0] == 1 && out[2] == 3);
    CHECK(ring.write(in + 5, 6) == 6);  // wraps around
    CHECK(ring.readable() == 8);
    CHECK(ring.peek(out, 2) == 2 && out[0] == 4 && out[1] == 5);
    CHECK(ring.readable() == 8);  // peek must not consume
    CHECK(ring.read(out, 8) == 8);
    CHECK(out[0] == 4 && out[1] == 5 && out[2] == 6 && out[7] == 11);
    CHECK(ring.readable() == 0);
    CHECK(ring.write(in, 9) == 8);
}

void test_rle() {
    std::vector<uint8_t> data;
    for (int i = 0; i < 5; ++i) data.push_back(0x00);
    data.push_back(0xFF);
    for (int i = 0; i < 300; ++i) data.push_back(0xAA);

    const auto enc = vtg::rle_encode(data.data(), data.size());
    CHECK(enc.size() == 2 * (1 + 1 + 2));  // 5x00, 1xFF, 255xAA, 45xAA
    std::vector<uint8_t> dec(data.size());
    CHECK(vtg::rle_decode(enc.data(), enc.size(), dec.data(), dec.size()));
    CHECK(dec == data);

    const uint8_t bad1[] = {0, 1};
    const uint8_t bad2[] = {4, 1};
    CHECK(!vtg::rle_decode(bad1, 2, dec.data(), dec.size()));
    CHECK(!vtg::rle_decode(bad2, 2, dec.data(), 2));
    CHECK(!vtg::rle_decode(enc.data(), enc.size() - 1, dec.data(), dec.size()));
}

}  // namespace

int main() {
    test_utf8();
    test_layout();
    test_protocol();
    test_subtitle();
    test_framebuffer();
    test_ring();
    test_rle();

    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
