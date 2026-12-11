import Foundation

/// Ready-made sentences for read-aloud practice, used until the corpus has
/// something better.  Everyday travel/ordering phrases, graded by length.
enum PracticeDefaults {

    /// The sentence after `current`, wrapping around.  Unknown values start at
    /// the beginning, so the button always changes something.
    static func next(after current: String) -> String {
        guard let index = sentences.firstIndex(of: current) else {
            return sentences[0]
        }
        return sentences[(index + 1) % sentences.count]
    }

    static let sentences: [String] = [
        "Where is the train station?",
        "Could you show me the way?",
        "I would like a cup of coffee, please.",
        "How much does this cost?",
        "Could you say that again more slowly?",
        "I'm looking for a hotel near the airport.",
        "What time does the museum open?",
        "Thanks for your help, I really appreciate it.",
    ]
}
