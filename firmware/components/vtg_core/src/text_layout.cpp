#include "vtg/text_layout.h"

#include "vtg/utf8.h"

namespace vtg {
namespace {

struct Token {
    std::string text;
    size_t cells = 0;
    bool space_before = false;
    bool newline = false;
};

bool is_ascii_punct(uint32_t cp) {
    switch (cp) {
        case ',':
        case '.':
        case '!':
        case '?':
        case ';':
        case ':':
        case ')':
        case ']':
        case '}':
        case '%':
        case '\'':
        case '"':
            return true;
        default:
            return false;
    }
}

std::vector<Token> tokenize(std::string_view text) {
    std::vector<Token> tokens;
    std::string word;
    bool pending_space = false;

    auto flush_word = [&]() {
        if (word.empty()) return;
        Token t;
        t.text = word;
        t.cells = text_cells(word);
        t.space_before = pending_space;
        tokens.push_back(std::move(t));
        word.clear();
        pending_space = false;
    };

    for (size_t i = 0; i < text.size();) {
        Rune r;
        if (!utf8_decode(text, i, r)) {
            ++i;  // drop invalid byte; decoder callers validate separately
            continue;
        }
        i += r.len;

        if (r.cp == '\n') {
            flush_word();
            Token t;
            t.newline = true;
            tokens.push_back(std::move(t));
            pending_space = false;
            continue;
        }
        if (r.cp == ' ' || r.cp == '\t' || r.cp == '\r') {
            flush_word();
            pending_space = true;
            continue;
        }
        if (rune_cells(r.cp) == 2) {
            flush_word();
            Token t;
            t.text.assign(text.substr(i - r.len, r.len));
            t.cells = 2;
            t.space_before = pending_space;
            tokens.push_back(std::move(t));
            pending_space = false;
            continue;
        }
        if (is_ascii_punct(r.cp) && !word.empty()) {
            word.append(text.substr(i - r.len, r.len));
            continue;
        }
        word.append(text.substr(i - r.len, r.len));
    }
    flush_word();
    return tokens;
}

void trim_trailing_spaces(std::string& s) {
    while (!s.empty() && s.back() == ' ') s.pop_back();
}

}  // namespace

std::string ellipsize(std::string_view line, size_t max_cells) {
    if (max_cells == 0) return {};
    if (text_cells(line) <= max_cells) return std::string(line);
    if (max_cells == 1) return "\xE2\x80\xA6";  // U+2026
    std::string out = utf8_truncate_cells(line, max_cells - 1);
    trim_trailing_spaces(out);
    out += "\xE2\x80\xA6";
    return out;
}

std::vector<std::string> wrap_text(std::string_view text, const LayoutOptions& opt,
                                   bool* truncated) {
    if (truncated) *truncated = false;
    std::vector<std::string> lines;
    if (opt.max_cells == 0) return lines;

    const auto tokens = tokenize(text);
    std::string line;
    size_t cells = 0;

    auto flush = [&]() {
        trim_trailing_spaces(line);
        if (!line.empty()) lines.push_back(line);
        line.clear();
        cells = 0;
    };

    for (const auto& tok : tokens) {
        if (tok.newline) {
            flush();
            continue;
        }

        const size_t sep = (line.empty() || !tok.space_before) ? 0 : 1;
        if (cells + sep + tok.cells <= opt.max_cells) {
            if (sep) {
                line += ' ';
                ++cells;
            }
            line += tok.text;
            cells += tok.cells;
            continue;
        }

        // Token does not fit on the current line.
        if (!line.empty()) flush();

        if (tok.cells <= opt.max_cells) {
            line = tok.text;
            cells = tok.cells;
            continue;
        }

        // Hard-split an over-long token at rune boundaries.
        size_t i = 0;
        while (i < tok.text.size()) {
            Rune r;
            if (!utf8_decode(tok.text, i, r)) {
                ++i;
                continue;
            }
            const size_t w = static_cast<size_t>(rune_cells(r.cp));
            if (cells + w > opt.max_cells) flush();
            line.append(tok.text.substr(i, r.len));
            cells += w;
            i += r.len;
        }
    }
    flush();

    if (opt.max_lines && lines.size() > opt.max_lines) {
        lines.resize(opt.max_lines);
        if (truncated) *truncated = true;
        if (opt.ellipsis) {
            std::string& last = lines.back();
            if (text_cells(last) + 1 <= opt.max_cells) {
                last += "\xE2\x80\xA6";
            } else {
                last = ellipsize(last, opt.max_cells);
            }
        }
    }
    return lines;
}

}  // namespace vtg
