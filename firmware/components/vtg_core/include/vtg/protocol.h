#pragma once
// v1 wire protocol: newline-delimited JSON (NDJSON) over WebSocket text frames
// or UDP datagrams.  See docs/03-protocol.md for the full specification.
//
// Backwards compatibility: a UDP packet that does not start with '{' is
// treated as a plain UTF-8 subtitle line (the SmartGlasses_LiveTranslation
// behaviour), so the glasses can be driven by the simplest possible sender.

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace vtg {

enum class MsgType : uint8_t {
    Unknown = 0,
    Hello,
    HelloAck,
    Subtitle,
    Config,
    Status,
    Ping,
    Pong,
    Clear,
    Frame,
    Ack,
    Error,
    // Phone -> glasses advertisement of the phone's own WebSocket URI
    // ({"t":"advert","uri":"ws://ip:8765/v1"}).  Sent as a UDP broadcast so a
    // glasses that joined a different Wi-Fi can follow the phone without
    // manual re-provisioning.
    Advert,
};

struct Message {
    MsgType type = MsgType::Unknown;
    uint32_t seq = 0;

    // Subtitle ("sub").
    uint32_t id = 0;
    bool is_final = true;
    std::string text;
    std::string source_text;
    std::string lang;
    std::string source_lang;
    uint32_t ttl_ms = 0;

    // Config ("cfg") -- presence flags distinguish "unset" from zero.
    bool has_brightness = false;
    uint8_t brightness = 0;  // 0..255
    bool has_max_lines = false;
    uint8_t max_lines = 0;   // 1..6
    bool has_max_cells = false;
    uint8_t max_cells = 0;   // 4..64
    bool has_show_source = false;
    bool show_source = false;
    bool has_ttl = false;
    uint32_t ttl = 0;

    // Status / heartbeat ("status").
    int battery = -1;  // percent, -1 = unknown
    int rssi = 0;      // dBm
    std::string firmware;
    std::string model;

    // Framebuffer tile ("fb"): 1bpp RLE, origin top-left.
    uint16_t fx = 0, fy = 0, fw = 0, fh = 0;
    std::vector<uint8_t> frame_rle;

    // Hello.
    std::string device_id;

    // Ping/pong.
    uint32_t ts = 0;

    // Advert ("advert") -- the phone's WebSocket URI.
    std::string uri;

    // Error.
    std::string error;
};

const char* msg_type_name(MsgType t);

// Returns false on malformed input (bad JSON, unknown type, out-of-range
// values).  On success `out` is fully replaced.
bool decode_message(std::string_view line, Message& out, std::string* err = nullptr);

// Serialise a message as one NDJSON line (no trailing newline).
std::string encode_message(const Message& msg);

std::string base64_encode(const uint8_t* data, size_t len);
bool base64_decode(std::string_view in, std::vector<uint8_t>& out);

}  // namespace vtg
