#include "vtg/subtitle.h"

#include <algorithm>

namespace vtg {

SubtitleModel::SubtitleModel(SubtitleOptions opt) : opt_(opt) {}

void SubtitleModel::set_options(const SubtitleOptions& opt) {
    opt_ = opt;
    if (opt_.history == 0) opt_.history = 1;
    trim_to_history();
    ++revision_;
}

bool SubtitleModel::expired(const SubtitleEntry& e, uint32_t now_ms) {
    // Signed subtraction keeps this correct across the 49-day millis wrap.
    return static_cast<int32_t>(now_ms - e.born_ms) > static_cast<int32_t>(e.ttl_ms);
}

void SubtitleModel::on_partial(uint32_t id, std::string text, std::string source_text,
                               uint32_t now_ms) {
    if (!entries_.empty() && entries_.back().kind == SubtitleKind::Partial) {
        auto& live = entries_.back();
        live.id = id ? id : live.id;
        live.text = std::move(text);
        if (!source_text.empty()) live.source_text = std::move(source_text);
        live.born_ms = now_ms;
        live.ttl_ms = opt_.partial_ttl_ms;
    } else {
        SubtitleEntry e;
        e.id = id;
        e.kind = SubtitleKind::Partial;
        e.text = std::move(text);
        e.source_text = std::move(source_text);
        e.born_ms = now_ms;
        e.ttl_ms = opt_.partial_ttl_ms;
        entries_.push_back(std::move(e));
    }
    trim_to_history();
    ++revision_;
}

void SubtitleModel::on_final(uint32_t id, std::string text, std::string source_text,
                             uint32_t ttl_ms, uint32_t now_ms) {
    // Any live partial is superseded by the final result.
    while (!entries_.empty() && entries_.back().kind == SubtitleKind::Partial) {
        entries_.pop_back();
    }

    SubtitleEntry e;
    e.id = id;
    e.kind = SubtitleKind::Final;
    e.text = std::move(text);
    e.source_text = std::move(source_text);
    e.born_ms = now_ms;
    e.ttl_ms = ttl_ms ? ttl_ms : opt_.default_ttl_ms;
    entries_.push_back(std::move(e));
    trim_to_history();
    ++revision_;
}

void SubtitleModel::clear() {
    if (entries_.empty()) return;
    entries_.clear();
    ++revision_;
}

void SubtitleModel::tick(uint32_t now_ms) {
    const size_t before = entries_.size();
    while (!entries_.empty() && expired(entries_.front(), now_ms)) {
        entries_.pop_front();
    }
    if (entries_.size() != before) ++revision_;
}

std::vector<SubtitleEntry> SubtitleModel::visible(uint32_t now_ms) const {
    std::vector<SubtitleEntry> out;
    out.reserve(entries_.size());
    for (const auto& e : entries_) {
        if (!expired(e, now_ms) && !e.text.empty()) out.push_back(e);
    }
    return out;
}

bool SubtitleModel::empty(uint32_t now_ms) const {
    for (const auto& e : entries_) {
        if (!expired(e, now_ms) && !e.text.empty()) return false;
    }
    return true;
}

void SubtitleModel::trim_to_history() {
    while (entries_.size() > opt_.history) entries_.pop_front();
}

}  // namespace vtg
