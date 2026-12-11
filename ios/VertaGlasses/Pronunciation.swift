import Foundation

/// Word-level comparison between a target sentence and what was heard, used by
/// the read-aloud practice mode.  Pure logic so it can be unit-tested.
enum Pronunciation {

    enum Status: String {
        case correct    // same word
        case close      // one edit away: usually an accent/ending slip
        case missing    // in the target but not heard
    }

    struct WordResult: Equatable {
        let target: String
        let heard: String?
        let status: Status
    }

    struct Result: Equatable {
        let score: Int
        let words: [WordResult]
        let extras: [String]

        var correctCount: Int { words.filter { $0.status == .correct }.count }
        var closeCount: Int { words.filter { $0.status == .close }.count }
        var missingCount: Int { words.filter { $0.status == .missing }.count }
    }

    /// Score 0–100: correct words count fully, near-misses half, misses zero.
    /// Extra words the user added do not lower the score but are reported.
    static func score(target: String, heard: String) -> Result {
        let targetWords = tokenize(target)
        let heardWords = tokenize(heard)
        guard !targetWords.isEmpty else {
            return Result(score: 0, words: [], extras: heardWords)
        }
        guard !heardWords.isEmpty else {
            return Result(score: 0,
                          words: targetWords.map { WordResult(target: $0, heard: nil, status: .missing) },
                          extras: [])
        }

        // Needleman–Wunsch style alignment: substitution cost 0 (same), 1
        // (close), 2 (different); insert/delete cost 1.
        let n = targetWords.count, m = heardWords.count
        var cost = Array(repeating: Array(repeating: 0, count: m + 1), count: n + 1)
        for i in 1...n { cost[i][0] = i }
        for j in 1...m { cost[0][j] = j }
        for i in 1...n {
            for j in 1...m {
                let sub = cost[i - 1][j - 1] + substitutionCost(targetWords[i - 1], heardWords[j - 1])
                let del = cost[i - 1][j] + 1
                let ins = cost[i][j - 1] + 1
                cost[i][j] = min(sub, del, ins)
            }
        }

        var words: [WordResult] = []
        var extras: [String] = []
        var i = n, j = m
        while i > 0 || j > 0 {
            if i > 0, j > 0,
               cost[i][j] == cost[i - 1][j - 1] + substitutionCost(targetWords[i - 1], heardWords[j - 1]) {
                let t = targetWords[i - 1], h = heardWords[j - 1]
                let status: Status = t == h ? .correct : .close
                // substitutionCost == 3 is never chosen (delete+insert is
                // cheaper), so reaching here means same or near-miss.
                words.append(WordResult(target: t, heard: h, status: status))
                i -= 1; j -= 1
            } else if i > 0, cost[i][j] == cost[i - 1][j] + 1 {
                words.append(WordResult(target: targetWords[i - 1], heard: nil, status: .missing))
                i -= 1
            } else {
                extras.append(heardWords[j - 1])
                j -= 1
            }
        }
        words.reverse()
        extras.reverse()

        let earned = Double(words.filter { $0.status == .correct }.count)
            + 0.5 * Double(words.filter { $0.status == .close }.count)
        let score = Int((earned / Double(n) * 100).rounded())
        return Result(score: max(0, min(100, score)), words: words, extras: extras)
    }

    private static func substitutionCost(_ a: String, _ b: String) -> Int {
        if a == b { return 0 }
        if a.count >= 4, b.count >= 4, editDistance(a, b) <= 1 { return 1 }
        // Worse than deleting one word and inserting the other (1 + 1), so
        // unrelated words are reported as missing + extra instead of "close".
        return 3
    }

    static func tokenize(_ text: String) -> [String] {
        text.lowercased()
            .split { !$0.isLetter && !$0.isNumber }
            .map(String.init)
    }

    static func editDistance(_ a: String, _ b: String) -> Int {
        let x = Array(a), y = Array(b)
        var prev = Array(0...y.count)
        var cur = Array(repeating: 0, count: y.count + 1)
        for i in 1...max(x.count, 1) where !x.isEmpty {
            cur[0] = i
            for j in 1...max(y.count, 1) where !y.isEmpty {
                cur[j] = x[i - 1] == y[j - 1]
                    ? prev[j - 1]
                    : 1 + min(prev[j - 1], prev[j], cur[j - 1])
            }
            swap(&prev, &cur)
        }
        return y.isEmpty ? x.count : prev[y.count]
    }
}
