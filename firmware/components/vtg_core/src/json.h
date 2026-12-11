#pragma once
// Minimal flat-object JSON reader/writer (no heap-heavy DOM, no exceptions).
// The v1 wire format only uses flat objects with string/number/bool/null
// values, which keeps the parser small and auditable on-device.

#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace vtg {
namespace json {

enum class Kind { String, Number, Bool, Null };

struct Value {
    Kind kind = Kind::Null;
    std::string str;
    double num = 0.0;
    bool boolean = false;
};

using Object = std::vector<std::pair<std::string, Value>>;

const Value* find(const Object& obj, std::string_view key);

// Parse exactly one flat object.  Duplicate keys: last one wins at the call
// site (find() returns the first, callers use lookup_number/string helpers).
bool parse_object(std::string_view in, Object& out, std::string& err);

// Append a JSON-escaped string (including surrounding quotes).  UTF-8 bytes
// pass through unchanged; control characters are escaped.
void append_string(std::string& out, std::string_view s);

}  // namespace json
}  // namespace vtg
