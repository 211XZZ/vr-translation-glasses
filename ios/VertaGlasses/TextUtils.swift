import Foundation

/// Pure text helpers, kept free of UI and audio so they can be unit-tested on
/// the host as well as used by the app.
enum TextUtils {

    /// Split on sentence punctuation, then cap each piece at `maxLength`
    /// characters (breaking on a comma when possible) so no subtitle has to be
    /// ellipsised on the glasses' three-line display.
    static func splitSentences(_ text: String, maxLength: Int = 60) -> [String] {
        var sentences: [String] = []
        var current = ""
        let stops = "。！？；;\n"
        let chars = Array(text)
        for (index, ch) in chars.enumerated() {
            current.append(ch)
            var boundary = stops.contains(ch) || ch == "!" || ch == "?"
            if ch == "." {
                // only a sentence end when followed by whitespace or nothing,
                // so "3.5" and "Mr.Smith" survive
                let next = index + 1 < chars.count ? chars[index + 1] : nil
                boundary = next == nil || next!.isWhitespace
            }
            if boundary {
                let piece = current.trimmingCharacters(in: .whitespacesAndNewlines)
                if !piece.isEmpty { sentences.append(piece) }
                current = ""
            }
        }
        let tail = current.trimmingCharacters(in: .whitespacesAndNewlines)
        if !tail.isEmpty { sentences.append(tail) }

        var packed: [String] = []
        for piece in sentences {
            var remaining = piece
            // Break by DISPLAY width: a Chinese character takes two cells, so
            // counting characters let chunks overflow the glasses' line.
            while cellWidth(remaining) > maxLength {
                var width = 0
                var boundary = remaining.startIndex
                for index in remaining.indices {
                    let w = cellWidth(String(remaining[index]))
                    if width + w > maxLength { break }
                    width += w
                    boundary = remaining.index(after: index)
                }
                let window = remaining[..<boundary]
                if let comma = window.lastIndex(where: { "，,、 ".contains($0) }) {
                    boundary = window.index(after: comma)
                }
                let head = String(remaining[..<boundary]).trimmingCharacters(in: .whitespaces)
                if !head.isEmpty { packed.append(head) }
                remaining = String(remaining[boundary...]).trimmingCharacters(in: .whitespaces)
                if remaining.isEmpty { break }
            }
            if !remaining.isEmpty { packed.append(remaining) }
        }
        return packed.isEmpty ? [text] : packed
    }

    /// Display width in character cells: CJK takes two, ASCII one.
    static func cellWidth(_ text: String) -> Int {
        text.unicodeScalars.reduce(0) { total, scalar in
            let wide = (0x1100...0x115F).contains(scalar.value)
                || (0x2E80...0xA4CF).contains(scalar.value)
                || (0xAC00...0xD7A3).contains(scalar.value)
                || (0xF900...0xFAFF).contains(scalar.value)
                || (0xFE30...0xFE6F).contains(scalar.value)
                || (0xFF00...0xFF60).contains(scalar.value)
                || (0xFFE0...0xFFE6).contains(scalar.value)
            return total + (wide ? 2 : 1)
        }
    }

    /// Split text into pages that each fit the glasses display (default
    /// 3 lines x 16 cells).  Breaks at spaces when possible, otherwise at a
    /// cell boundary, so a long sentence is shown as a sequence of pages
    /// instead of being truncated to its tail.
    static func paginate(_ text: String, cellsPerLine: Int = 16, lines: Int = 3) -> [String] {
        let limit = max(4, cellsPerLine * lines)
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return [] }
        if cellWidth(trimmed) <= limit { return [trimmed] }

        var pages: [String] = []
        var current = ""
        var currentWidth = 0

        func flush() {
            let piece = current.trimmingCharacters(in: .whitespaces)
            if !piece.isEmpty { pages.append(piece) }
            current = ""
            currentWidth = 0
        }

        for character in trimmed {
            let width = cellWidth(String(character))
            if currentWidth + width > limit {
                // prefer breaking after the last space for latin text
                if let space = current.lastIndex(of: " "),
                   current.distance(from: current.startIndex, to: space) > 4 {
                    let head = String(current[..<space])
                    let tail = String(current[current.index(after: space)...])
                    current = head
                    flush()
                    current = tail
                    currentWidth = cellWidth(tail)
                    if currentWidth + width > limit { flush() }
                } else {
                    flush()
                }
            }
            current.append(character)
            currentWidth += width
        }
        flush()
        return pages.isEmpty ? [trimmed] : pages
    }

    /// Reading time for one page: ~3 words/second plus a moment to look up,
    /// clamped so short pages do not flash and long ones do not drag.
    static func pageSeconds(for page: String) -> Double {
        let words = max(1, page.split { $0 == " " }.count)
        return min(6.5, max(2.8, 1.2 + 0.36 * Double(words)))
    }

    /// Whether the translation really happened.  Apple's translator returns the
    /// input unchanged when it cannot handle a sentence, and that used to be
    /// pushed to the glasses as "Chinese translated into Chinese".
    static func isTranslated(_ output: String, from source: String, target: String) -> Bool {
        let out = output.trimmingCharacters(in: .whitespacesAndNewlines)
        let src = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !out.isEmpty, out != src else { return false }
        if target == "en" {
            let cjk = out.unicodeScalars.filter { (0x4E00...0x9FFF).contains($0.value) }.count
            return cjk == 0
        }
        if target == "zh" {
            let cjk = out.unicodeScalars.filter { (0x4E00...0x9FFF).contains($0.value) }.count
            return cjk > 0
        }
        return true
    }

    /// No Chinese characters and at least two Latin words → treat as English.
    static func looksLikeEnglish(_ text: String) -> Bool {
        let cjk = text.unicodeScalars.filter { (0x4E00...0x9FFF).contains($0.value) }.count
        if cjk > 0 { return false }
        let words = text.split { !$0.isLetter }.count
        return words >= 2
    }

    /// Remove spaces and punctuation so near-identical repeats can be spotted.
    static func normalize(_ text: String) -> String {
        let strip = CharacterSet.whitespacesAndNewlines.union(.punctuationCharacters)
        return text.components(separatedBy: strip).joined()
    }
}
