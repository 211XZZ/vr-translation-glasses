#include "json.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace vtg {
namespace json {
namespace {

struct Parser {
    std::string_view s;
    size_t i = 0;
    std::string err;

    bool eof() const { return i >= s.size(); }
    char peek() const { return eof() ? '\0' : s[i]; }

    void skip_ws() {
        while (!eof()) {
            const char c = s[i];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                ++i;
            } else {
                break;
            }
        }
    }

    bool fail(const char* msg) {
        if (err.empty()) err = msg;
        return false;
    }

    static int hex_val(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    bool parse_hex4(uint32_t& out) {
        if (i + 4 > s.size()) return fail("truncated \\u escape");
        out = 0;
        for (int k = 0; k < 4; ++k) {
            const int v = hex_val(s[i + k]);
            if (v < 0) return fail("bad \\u escape");
            out = (out << 4) | static_cast<uint32_t>(v);
        }
        i += 4;
        return true;
    }

    bool parse_string(std::string& out) {
        if (peek() != '"') return fail("expected string");
        ++i;
        out.clear();
        while (!eof()) {
            const unsigned char c = static_cast<unsigned char>(s[i++]);
            if (c == '"') return true;
            if (c < 0x20) return fail("control character in string");
            if (c != '\\') {
                out.push_back(static_cast<char>(c));
                continue;
            }
            if (eof()) return fail("truncated escape");
            const char e = s[i++];
            switch (e) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    uint32_t cp = 0;
                    if (!parse_hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (i + 1 >= s.size() || s[i] != '\\' || s[i + 1] != 'u') {
                            return fail("lone high surrogate");
                        }
                        i += 2;
                        uint32_t low = 0;
                        if (!parse_hex4(low)) return false;
                        if (low < 0xDC00 || low > 0xDFFF) return fail("bad low surrogate");
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        return fail("lone low surrogate");
                    }
                    char buf[4];
                    size_t n = 0;
                    if (cp <= 0x7F) {
                        buf[n++] = static_cast<char>(cp);
                    } else if (cp <= 0x7FF) {
                        buf[n++] = static_cast<char>(0xC0 | (cp >> 6));
                        buf[n++] = static_cast<char>(0x80 | (cp & 0x3F));
                    } else if (cp <= 0xFFFF) {
                        buf[n++] = static_cast<char>(0xE0 | (cp >> 12));
                        buf[n++] = static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        buf[n++] = static_cast<char>(0x80 | (cp & 0x3F));
                    } else {
                        buf[n++] = static_cast<char>(0xF0 | (cp >> 18));
                        buf[n++] = static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
                        buf[n++] = static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        buf[n++] = static_cast<char>(0x80 | (cp & 0x3F));
                    }
                    out.append(buf, n);
                    break;
                }
                default:
                    return fail("unknown escape");
            }
        }
        return fail("unterminated string");
    }

    bool parse_number(Value& v) {
        const size_t start = i;
        if (peek() == '-') ++i;
        while (!eof() && ((peek() >= '0' && peek() <= '9') || peek() == '.' || peek() == 'e' ||
                          peek() == 'E' || peek() == '+' || peek() == '-')) {
            ++i;
        }
        if (i == start) return fail("bad number");
        std::string tmp(s.substr(start, i - start));
        char* end = nullptr;
        const double d = std::strtod(tmp.c_str(), &end);
        if (!end || *end != '\0' || !std::isfinite(d)) return fail("bad number");
        v.kind = Kind::Number;
        v.num = d;
        return true;
    }

    bool parse_value(Value& v) {
        skip_ws();
        switch (peek()) {
            case '"':
                v.kind = Kind::String;
                return parse_string(v.str);
            case '{':
            case '[':
                return fail("nested values unsupported");
            case 't':
                if (s.substr(i, 4) != "true") return fail("bad literal");
                i += 4;
                v.kind = Kind::Bool;
                v.boolean = true;
                return true;
            case 'f':
                if (s.substr(i, 5) != "false") return fail("bad literal");
                i += 5;
                v.kind = Kind::Bool;
                v.boolean = false;
                return true;
            case 'n':
                if (s.substr(i, 4) != "null") return fail("bad literal");
                i += 4;
                v.kind = Kind::Null;
                return true;
            default:
                return parse_number(v);
        }
    }

    bool parse_object(Object& out) {
        skip_ws();
        if (peek() != '{') return fail("expected object");
        ++i;
        skip_ws();
        if (peek() == '}') {
            ++i;
            return true;
        }
        while (true) {
            skip_ws();
            std::string key;
            if (!parse_string(key)) return false;
            skip_ws();
            if (peek() != ':') return fail("expected ':'");
            ++i;
            Value v;
            if (!parse_value(v)) return false;
            out.emplace_back(std::move(key), std::move(v));
            skip_ws();
            if (peek() == ',') {
                ++i;
                continue;
            }
            if (peek() == '}') {
                ++i;
                return true;
            }
            return fail("expected ',' or '}'");
        }
    }
};

void append_control_escape(std::string& out, unsigned char c) {
    static const char* hex = "0123456789abcdef";
    out += "\\u00";
    out.push_back(hex[(c >> 4) & 0xF]);
    out.push_back(hex[c & 0xF]);
}

}  // namespace

const Value* find(const Object& obj, std::string_view key) {
    for (const auto& kv : obj) {
        if (kv.first == key) return &kv.second;
    }
    return nullptr;
}

bool parse_object(std::string_view in, Object& out, std::string& err) {
    Parser p;
    p.s = in;
    out.clear();
    if (!p.parse_object(out)) {
        err = p.err.empty() ? "parse error" : p.err;
        return false;
    }
    p.skip_ws();
    if (!p.eof()) {
        err = "trailing data";
        return false;
    }
    return true;
}

void append_string(std::string& out, std::string_view s) {
    out.push_back('"');
    for (const char ch : s) {
        const unsigned char c = static_cast<unsigned char>(ch);
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    append_control_escape(out, c);
                } else {
                    out.push_back(ch);
                }
        }
    }
    out.push_back('"');
}

}  // namespace json
}  // namespace vtg
