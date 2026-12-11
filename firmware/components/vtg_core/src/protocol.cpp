#include "vtg/protocol.h"

#include <cstdio>
#include <cstring>

#include "json.h"
#include "vtg/utf8.h"

namespace vtg {
namespace {

const json::Value* field(const json::Object& o, std::string_view a, std::string_view b = {}) {
    const json::Value* v = json::find(o, a);
    if (!v && !b.empty()) v = json::find(o, b);
    return v;
}

bool as_string(const json::Value* v, std::string& out) {
    if (!v || v->kind != json::Kind::String) return false;
    out = v->str;
    return true;
}

bool as_int(const json::Value* v, long& out) {
    if (!v || v->kind != json::Kind::Number) return false;
    out = static_cast<long>(v->num);
    return static_cast<double>(out) == v->num;
}

bool as_bool(const json::Value* v, bool& out) {
    if (!v) return false;
    if (v->kind == json::Kind::Bool) {
        out = v->boolean;
        return true;
    }
    if (v->kind == json::Kind::Number) {
        out = v->num != 0;
        return true;
    }
    return false;
}

MsgType type_from_name(std::string_view s) {
    if (s == "hello") return MsgType::Hello;
    if (s == "hello_ack" || s == "hello-ack") return MsgType::HelloAck;
    if (s == "sub" || s == "subtitle") return MsgType::Subtitle;
    if (s == "cfg" || s == "config") return MsgType::Config;
    if (s == "status") return MsgType::Status;
    if (s == "ping") return MsgType::Ping;
    if (s == "pong") return MsgType::Pong;
    if (s == "clear") return MsgType::Clear;
    if (s == "fb" || s == "frame") return MsgType::Frame;
    if (s == "ack") return MsgType::Ack;
    if (s == "err" || s == "error") return MsgType::Error;
    if (s == "advert") return MsgType::Advert;
    return MsgType::Unknown;
}

const char* type_to_name(MsgType t) {
    switch (t) {
        case MsgType::Hello: return "hello";
        case MsgType::HelloAck: return "hello_ack";
        case MsgType::Subtitle: return "sub";
        case MsgType::Config: return "cfg";
        case MsgType::Status: return "status";
        case MsgType::Ping: return "ping";
        case MsgType::Pong: return "pong";
        case MsgType::Clear: return "clear";
        case MsgType::Frame: return "fb";
        case MsgType::Ack: return "ack";
        case MsgType::Error: return "err";
        case MsgType::Advert: return "advert";
        default: return "unknown";
    }
}

void append_key(std::string& out, const char* key, bool first) {
    if (!first) out.push_back(',');
    json::append_string(out, key);
    out.push_back(':');
}

void append_str_field(std::string& out, const char* key, std::string_view val, bool& first) {
    append_key(out, key, first);
    json::append_string(out, val);
    first = false;
}

void append_num_field(std::string& out, const char* key, long val, bool& first) {
    append_key(out, key, first);
    out += std::to_string(val);
    first = false;
}

void append_bool_field(std::string& out, const char* key, bool val, bool& first) {
    append_key(out, key, first);
    out += val ? "true" : "false";
    first = false;
}

bool valid_text(std::string_view s) { return utf8_is_printable(s); }

}  // namespace

const char* msg_type_name(MsgType t) { return type_to_name(t); }

bool decode_message(std::string_view line, Message& out, std::string* err) {
    out = Message{};
    auto fail = [&](const char* m) {
        if (err) *err = m;
        return false;
    };

    while (!line.empty() && (line.back() == '\r' || line.back() == '\n' || line.back() == ' ')) {
        line.remove_suffix(1);
    }
    while (!line.empty() && line.front() == ' ') line.remove_prefix(1);
    if (line.empty()) return fail("empty message");
    if (line.size() > 8192) return fail("message too large");

    // Legacy plain-text UDP subtitle.
    if (line.front() != '{') {
        if (!valid_text(line)) return fail("invalid utf-8");
        out.type = MsgType::Subtitle;
        out.is_final = true;
        out.text = std::string(line);
        return true;
    }

    json::Object obj;
    std::string jerr;
    if (!json::parse_object(line, obj, jerr)) {
        return fail(jerr.empty() ? "bad json" : jerr.c_str());
    }

    std::string t;
    if (!as_string(field(obj, "t", "type"), t)) return fail("missing type");
    out.type = type_from_name(t);
    if (out.type == MsgType::Unknown) return fail("unknown type");

    long n = 0;
    if (as_int(field(obj, "seq"), n)) out.seq = static_cast<uint32_t>(n);
    if (as_int(field(obj, "ts"), n)) out.ts = static_cast<uint32_t>(n);

    switch (out.type) {
        case MsgType::Subtitle: {
            as_int(field(obj, "id"), n);
            out.id = static_cast<uint32_t>(n);
            as_string(field(obj, "txt", "text"), out.text);
            as_string(field(obj, "src", "source"), out.source_text);
            as_string(field(obj, "lang"), out.lang);
            as_string(field(obj, "slang"), out.source_lang);
            if (as_int(field(obj, "ttl"), n)) out.ttl_ms = static_cast<uint32_t>(n > 0 ? n : 0);

            std::string kind;
            bool b = false;
            if (as_string(field(obj, "k", "kind"), kind)) {
                out.is_final = (kind != "partial" && kind != "interim");
            } else if (as_bool(field(obj, "final"), b)) {
                out.is_final = b;
            }
            if (out.text.size() > 4096) return fail("subtitle too long");
            if (!valid_text(out.text) || !valid_text(out.source_text)) {
                return fail("invalid utf-8 in subtitle");
            }
            if (out.text.empty() && out.source_text.empty()) return fail("empty subtitle");
            return true;
        }

        case MsgType::Config: {
            bool b = false;
            if (as_int(field(obj, "brightness"), n)) {
                if (n < 0 || n > 255) return fail("brightness range");
                out.has_brightness = true;
                out.brightness = static_cast<uint8_t>(n);
            }
            if (as_int(field(obj, "lines"), n)) {
                if (n < 1 || n > 6) return fail("lines range");
                out.has_max_lines = true;
                out.max_lines = static_cast<uint8_t>(n);
            }
            if (as_int(field(obj, "cells"), n)) {
                if (n < 4 || n > 64) return fail("cells range");
                out.has_max_cells = true;
                out.max_cells = static_cast<uint8_t>(n);
            }
            if (as_bool(field(obj, "show_src"), b)) {
                out.has_show_source = true;
                out.show_source = b;
            }
            if (as_int(field(obj, "ttl"), n)) {
                if (n < 500 || n > 120000) return fail("ttl range");
                out.has_ttl = true;
                out.ttl = static_cast<uint32_t>(n);
            }
            return true;
        }

        case MsgType::Status: {
            if (as_int(field(obj, "battery"), n)) {
                if (n < -1 || n > 100) return fail("battery range");
                out.battery = static_cast<int>(n);
            }
            if (as_int(field(obj, "rssi"), n)) out.rssi = static_cast<int>(n);
            as_string(field(obj, "fw"), out.firmware);
            as_string(field(obj, "model"), out.model);
            return true;
        }

        case MsgType::Frame: {
            if (!as_int(field(obj, "x"), n) || n < 0 || n > 4096) return fail("fb x");
            out.fx = static_cast<uint16_t>(n);
            if (!as_int(field(obj, "y"), n) || n < 0 || n > 4096) return fail("fb y");
            out.fy = static_cast<uint16_t>(n);
            if (!as_int(field(obj, "w"), n) || n < 1 || n > 1024) return fail("fb w");
            out.fw = static_cast<uint16_t>(n);
            if (!as_int(field(obj, "h"), n) || n < 1 || n > 1024) return fail("fb h");
            out.fh = static_cast<uint16_t>(n);
            std::string data;
            if (!as_string(field(obj, "d"), data)) return fail("fb data");
            if (!base64_decode(data, out.frame_rle)) return fail("fb base64");
            if (out.frame_rle.empty() || out.frame_rle.size() > 4096) return fail("fb size");
            return true;
        }

        case MsgType::Hello: {
            as_string(field(obj, "id", "device"), out.device_id);
            as_string(field(obj, "fw"), out.firmware);
            as_string(field(obj, "model"), out.model);
            return true;
        }

        case MsgType::HelloAck:
        case MsgType::Ack:
        case MsgType::Ping:
        case MsgType::Pong:
        case MsgType::Clear:
            return true;

        case MsgType::Error:
            as_string(field(obj, "error", "msg"), out.error);
            return true;

        case MsgType::Advert: {
            if (!as_string(field(obj, "uri", "server"), out.uri)) return fail("advert uri");
            if (out.uri.rfind("ws://", 0) != 0 && out.uri.rfind("wss://", 0) != 0) {
                return fail("advert uri scheme");
            }
            if (out.uri.size() > 128) return fail("advert uri too long");
            return true;
        }

        default:
            return fail("unhandled type");
    }
}

std::string encode_message(const Message& m) {
    std::string out = "{\"v\":1";
    bool first = false;
    append_key(out, "t", first);
    json::append_string(out, type_to_name(m.type));
    first = false;

    switch (m.type) {
        case MsgType::Subtitle:
            append_num_field(out, "id", m.id, first);
            append_str_field(out, "k", m.is_final ? "final" : "partial", first);
            append_str_field(out, "txt", m.text, first);
            if (!m.source_text.empty()) append_str_field(out, "src", m.source_text, first);
            if (!m.lang.empty()) append_str_field(out, "lang", m.lang, first);
            if (!m.source_lang.empty()) append_str_field(out, "slang", m.source_lang, first);
            if (m.ttl_ms) append_num_field(out, "ttl", m.ttl_ms, first);
            break;
        case MsgType::Config:
            if (m.has_brightness) append_num_field(out, "brightness", m.brightness, first);
            if (m.has_max_lines) append_num_field(out, "lines", m.max_lines, first);
            if (m.has_max_cells) append_num_field(out, "cells", m.max_cells, first);
            if (m.has_show_source) append_bool_field(out, "show_src", m.show_source, first);
            if (m.has_ttl) append_num_field(out, "ttl", m.ttl, first);
            break;
        case MsgType::Status:
            append_num_field(out, "battery", m.battery, first);
            append_num_field(out, "rssi", m.rssi, first);
            if (!m.firmware.empty()) append_str_field(out, "fw", m.firmware, first);
            if (!m.model.empty()) append_str_field(out, "model", m.model, first);
            break;
        case MsgType::Frame: {
            append_num_field(out, "x", m.fx, first);
            append_num_field(out, "y", m.fy, first);
            append_num_field(out, "w", m.fw, first);
            append_num_field(out, "h", m.fh, first);
            append_str_field(out, "d", base64_encode(m.frame_rle.data(), m.frame_rle.size()),
                             first);
            break;
        }
        case MsgType::Hello:
            append_str_field(out, "id", m.device_id, first);
            append_str_field(out, "fw", m.firmware, first);
            append_str_field(out, "model", m.model, first);
            break;
        case MsgType::HelloAck:
            append_num_field(out, "seq", m.seq, first);
            break;
        case MsgType::Ping:
        case MsgType::Pong:
            append_num_field(out, "ts", m.ts, first);
            break;
        case MsgType::Ack:
            append_num_field(out, "seq", m.seq, first);
            break;
        case MsgType::Clear:
            break;
        case MsgType::Error:
            append_str_field(out, "error", m.error, first);
            break;
        case MsgType::Advert:
            append_str_field(out, "uri", m.uri, first);
            break;
        default:
            break;
    }
    out.push_back('}');
    return out;
}

std::string base64_encode(const uint8_t* data, size_t len) {
    static const char* tbl = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve(((len + 2) / 3) * 4);
    size_t i = 0;
    while (i + 2 < len) {
        const uint32_t v = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2];
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out.push_back(tbl[(v >> 6) & 0x3F]);
        out.push_back(tbl[v & 0x3F]);
        i += 3;
    }
    if (i + 1 == len) {
        const uint32_t v = data[i] << 16;
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out += "==";
    } else if (i + 2 == len) {
        const uint32_t v = (data[i] << 16) | (data[i + 1] << 8);
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out.push_back(tbl[(v >> 6) & 0x3F]);
        out.push_back('=');
    }
    return out;
}

bool base64_decode(std::string_view in, std::vector<uint8_t>& out) {
    static int8_t rev[256];
    static bool init = false;
    if (!init) {
        for (int i = 0; i < 256; ++i) rev[i] = -1;
        const char* tbl = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        for (int i = 0; i < 64; ++i) rev[static_cast<uint8_t>(tbl[i])] = static_cast<int8_t>(i);
        init = true;
    }
    out.clear();
    if (in.size() % 4 != 0) return false;
    out.reserve(in.size() / 4 * 3);
    for (size_t i = 0; i < in.size(); i += 4) {
        int pad = 0;
        int v[4] = {0, 0, 0, 0};
        for (int k = 0; k < 4; ++k) {
            const char c = in[i + k];
            if (c == '=') {
                if (i + 4 != in.size() || k < 2) return false;
                ++pad;
                v[k] = 0;
            } else {
                if (pad) return false;
                const int8_t d = rev[static_cast<uint8_t>(c)];
                if (d < 0) return false;
                v[k] = d;
            }
        }
        const uint32_t word = (v[0] << 18) | (v[1] << 12) | (v[2] << 6) | v[3];
        out.push_back(static_cast<uint8_t>(word >> 16));
        if (pad < 2) out.push_back(static_cast<uint8_t>(word >> 8));
        if (pad < 1) out.push_back(static_cast<uint8_t>(word));
    }
    return true;
}

}  // namespace vtg
