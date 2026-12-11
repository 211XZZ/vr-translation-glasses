import Combine
import Foundation

/// One sentence the user said or heard, with its translation.
struct SentenceRecord: Codable, Identifiable, Equatable {
    let id: UUID
    let date: Date
    let direction: String   // "zh>en" (said) or "en>zh" (heard)
    let source: String
    let translation: String

    var spokeChinese: Bool { direction.hasPrefix("zh") }

    init(id: UUID = UUID(), date: Date = Date(), direction: String,
         source: String, translation: String) {
        self.id = id
        self.date = date
        self.direction = direction
        self.source = source
        self.translation = translation
    }
}

/// Persistent log of everything recognised, so the learning happens after the
/// conversation: review the day's sentences, replay them, and later practise
/// them aloud.
final class CorpusStore: ObservableObject {

    @Published private(set) var records: [SentenceRecord] = []

    private let url: URL
    private let limit = 2000

    init() {
        let base = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        url = base.appendingPathComponent("corpus.json")
        load()
    }

    /// Injectable location so the persistence logic can be tested on the host.
    init(directory: URL) {
        url = directory.appendingPathComponent("corpus.json")
        load()
    }

    func add(source: String, translation: String, direction: String) {
        let trimmedSource = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmedSource.isEmpty else { return }
        let record = SentenceRecord(direction: direction,
                                    source: trimmedSource,
                                    translation: translation)
        records.append(record)
        if records.count > limit {
            records.removeFirst(records.count - limit)
        }
        save()
    }

    func delete(_ record: SentenceRecord) {
        records.removeAll { $0.id == record.id }
        save()
    }

    func clear() {
        records.removeAll()
        save()
    }

    /// Records grouped by calendar day, newest day first.
    func groupedByDay() -> [(day: Date, items: [SentenceRecord])] {
        let calendar = Calendar.current
        let groups = Dictionary(grouping: records) { calendar.startOfDay(for: $0.date) }
        return groups
            .map { (day: $0.key, items: $0.value.sorted { $0.date > $1.date }) }
            .sorted { $0.day > $1.day }
    }

    func countToday() -> Int {
        let calendar = Calendar.current
        let today = calendar.startOfDay(for: Date())
        return records.filter { calendar.startOfDay(for: $0.date) == today }.count
    }

    private func load() {
        guard let data = try? Data(contentsOf: url) else { return }
        let decoder = JSONDecoder()
        // Must match the encoder: iso8601 on both sides, otherwise decoding
        // fails silently and the corpus looks empty after every restart.
        decoder.dateDecodingStrategy = .iso8601
        guard let decoded = try? decoder.decode([SentenceRecord].self, from: data) else { return }
        records = decoded
    }

    private func save() {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        guard let data = try? encoder.encode(records) else { return }
        try? data.write(to: url, options: .atomic)
    }
}
