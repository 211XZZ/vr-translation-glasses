import SwiftUI

/// The day's sentences: read them again, replay them, delete the noise.
/// This is where the learning actually happens — during the conversation the
/// glasses only show the subtitle.
struct CorpusView: View {
    @ObservedObject var corpus: CorpusStore
    @ObservedObject var model: AppModel

    var body: some View {
        List {
            if corpus.records.isEmpty {
                Text("还没有记录。开始翻译后，每一句都会自动存进这里。")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            ForEach(corpus.groupedByDay(), id: \.day) { group in
                Section {
                    ForEach(group.items) { record in
                        row(record)
                    }
                    .onDelete { offsets in
                        for index in offsets {
                            corpus.delete(group.items[index])
                        }
                    }
                } header: {
                    Text(header(for: group.day, count: group.items.count))
                }
            }
        }
        .navigationTitle("语料本")
        .toolbar {
            if !corpus.records.isEmpty {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("清空", role: .destructive) { corpus.clear() }
                }
            }
        }
    }

    private func row(_ record: SentenceRecord) -> some View {
        Button {
            model.speak(record.spokeChinese ? record.translation : record.source)
        } label: {
            VStack(alignment: .leading, spacing: 4) {
                Text(record.translation)
                    .font(.system(.body, design: .rounded).weight(.semibold))
                Text(record.source)
                    .font(.system(.footnote, design: .rounded))
                    .foregroundStyle(.secondary)
            }
            .padding(.vertical, 2)
        }
        .buttonStyle(.plain)
    }

    private func header(for day: Date, count: Int) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "zh_CN")
        formatter.dateFormat = "M月d日 EEEE"
        return "\(formatter.string(from: day)) · \(count) 句"
    }
}
