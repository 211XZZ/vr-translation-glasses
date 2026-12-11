import SwiftUI

/// Read a sentence aloud and see which words landed.  This is the "speaking"
/// half of the learning loop: the glasses stay out of the way, the phone shows
/// the score word by word.
struct PracticeView: View {
    @ObservedObject var model: AppModel

    var body: some View {
        Form {
            Section {
                TextField("想练的英文句子", text: $model.practiceTarget, axis: .vertical)
                    .lineLimit(1...3)
                Button {
                    model.nextPracticeTarget()
                } label: {
                    Label("换一句", systemImage: "arrow.triangle.2.circlepath")
                }
                .buttonStyle(.borderless)

                Button {
                    model.practiceTarget = model.suggestPracticeTarget()
                } label: {
                    Label("用上一句译文", systemImage: "text.quote")
                }
                .buttonStyle(.borderless)

                Menu {
                    ForEach(PracticeDefaults.sentences, id: \.self) { sentence in
                        Button(sentence) { model.practiceTarget = sentence }
                    }
                } label: {
                    Label("从例句里选", systemImage: "list.bullet")
                }
            } footer: {
                Text("点「开始跟读」后朗读这句话")
            }

            Section {
                Button(model.practiceActive ? "结束跟读" : "开始跟读") {
                    if model.practiceActive {
                        model.stopPractice()
                    } else {
                        model.startPractice()
                    }
                }
                .frame(maxWidth: .infinity)
                .buttonStyle(.borderedProminent)
                .controlSize(.large)

                Button("先听一遍") {
                    model.speak(model.practiceTarget)
                }
                .frame(maxWidth: .infinity)
                .disabled(model.practiceTarget.isEmpty)
            }

            if let result = model.practiceResult {
                Section("评分") {
                    HStack {
                        Text("\(result.score)")
                            .font(.system(size: 44, weight: .bold, design: .rounded))
                            .foregroundStyle(color(for: result.score))
                        Text("/ 100")
                            .foregroundStyle(.secondary)
                        Spacer()
                        VStack(alignment: .trailing, spacing: 2) {
                            Text("准确 \(result.correctCount) · 接近 \(result.closeCount) · 漏读 \(result.missingCount)")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            if !result.extras.isEmpty {
                                Text("多读：" + result.extras.joined(separator: " "))
                                    .font(.caption)
                                    .foregroundStyle(.orange)
                            }
                        }
                    }
                    FlowRow(result.words)
                }

                Section {
                    ForEach(Array(result.words.enumerated()), id: \.offset) { _, word in
                        HStack {
                            Text(word.target)
                            Spacer()
                            Text(label(for: word.status))
                                .font(.caption)
                                .foregroundStyle(color(for: word.status))
                        }
                        .font(.system(.body, design: .monospaced))
                    }
                }
            }
        }
        .navigationTitle("跟读练习")
        .onAppear {
            if model.practiceTarget.isEmpty {
                model.practiceTarget = model.suggestPracticeTarget()
            }
        }
        .onDisappear {
            // Leaving the screen must not leave practice mode (and the pinned
            // English recogniser) running: that silently disables translation,
            // the corpus and the glasses subtitles.
            model.stopPractice()
        }
    }

    private func label(for status: Pronunciation.Status) -> String {
        switch status {
        case .correct: return "✓ 读对"
        case .close: return "≈ 接近"
        case .missing: return "✗ 漏读"
        }
    }

    private func color(for status: Pronunciation.Status) -> Color {
        switch status {
        case .correct: return .green
        case .close: return .orange
        case .missing: return .red
        }
    }

    private func color(for score: Int) -> Color {
        if score >= 85 { return .green }
        if score >= 60 { return .orange }
        return .red
    }
}

/// Minimal wrapping row of word chips.
private struct FlowRow: View {
    let words: [Pronunciation.WordResult]

    init(_ words: [Pronunciation.WordResult]) {
        self.words = words
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(words.enumerated()), id: \.offset) { _, word in
                Text(word.target)
                    .font(.system(.body, design: .rounded).weight(.semibold))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 4)
                    .background(background(word.status))
                    .clipShape(Capsule())
            }
        }
    }

    private func background(_ status: Pronunciation.Status) -> Color {
        switch status {
        case .correct: return Color.green.opacity(0.25)
        case .close: return Color.orange.opacity(0.25)
        case .missing: return Color.red.opacity(0.25)
        }
    }
}
