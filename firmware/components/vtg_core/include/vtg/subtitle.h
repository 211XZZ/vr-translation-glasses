#pragma once
// Subtitle timeline model: what should be on the HUD right now?
//
// The phone/server streams "partial" hypotheses while the user speaks and a
// "final" line when a sentence is committed.  A partial replaces the live
// line in place (no scrolling, no flicker); a final is appended to history and
// expires after a TTL.  Rendering is a pure function of the entries + clock.

#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

namespace vtg {

enum class SubtitleKind : uint8_t { Partial, Final };

struct SubtitleEntry {
    uint32_t id = 0;
    SubtitleKind kind = SubtitleKind::Final;
    std::string text;
    std::string source_text;  // optional original-language line
    std::string lang;         // BCP-47-ish tag for the target text
    uint32_t born_ms = 0;
    uint32_t ttl_ms = 8000;
};

struct SubtitleOptions {
    uint32_t default_ttl_ms = 8000;
    uint32_t partial_ttl_ms = 4000;
    size_t history = 8;  // max retained utterances
};

class SubtitleModel {
public:
    explicit SubtitleModel(SubtitleOptions opt = {});

    void set_options(const SubtitleOptions& opt);
    const SubtitleOptions& options() const { return opt_; }

    // `id` correlates partial/final updates.  id=0 is allowed and simply
    // replaces whatever partial is currently live.
    void on_partial(uint32_t id, std::string text, std::string source_text = {},
                    uint32_t now_ms = 0);
    void on_final(uint32_t id, std::string text, std::string source_text = {},
                  uint32_t ttl_ms = 0, uint32_t now_ms = 0);

    void clear();
    void tick(uint32_t now_ms);

    // Newest last; includes the live partial as the last element.
    std::vector<SubtitleEntry> visible(uint32_t now_ms) const;
    bool empty(uint32_t now_ms) const;
    size_t size() const { return entries_.size(); }

    // Monotonic counter; renderers re-draw only when this changes.
    uint32_t revision() const { return revision_; }

private:
    void trim_to_history();
    static bool expired(const SubtitleEntry& e, uint32_t now_ms);

    SubtitleOptions opt_;
    std::deque<SubtitleEntry> entries_;
    uint32_t revision_ = 1;
};

}  // namespace vtg
