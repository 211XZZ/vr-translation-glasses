import SwiftUI
import Translation

struct ContentView: View {
    @ObservedObject var model: AppModel

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    HStack {
                        Text("眼镜")
                        Spacer()
                        Text(model.clients > 0 ? "已连接 \(model.clients)" : "未连接")
                            .foregroundStyle(model.clients > 0 ? .green : .secondary)
                    }
                    Text(model.uri)
                        .font(.system(.footnote, design: .monospaced))
                        .textSelection(.enabled)
                } footer: {
                    if model.clients == 0 {
                        Text("把这个地址填进眼镜的配网页（连同一个 Wi-Fi）")
                    }
                }

                Section {
                    NavigationLink {
                        PracticeView(model: model)
                    } label: {
                        HStack {
                            Text("跟读练习")
                            Spacer()
                            if let result = model.practiceResult {
                                Text("\(result.score) 分")
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    NavigationLink {
                        CorpusView(corpus: model.corpus, model: model)
                    } label: {
                        HStack {
                            Text("语料本")
                            Spacer()
                            Text("\(model.corpus.records.count) 句")
                                .foregroundStyle(.secondary)
                        }
                    }
                }

                Section {
                    Button(model.speechRunning ? "停止" : "开始") {
                        model.toggleSpeech()
                    }
                    .frame(maxWidth: .infinity)
                    .buttonStyle(.borderedProminent)
                    .controlSize(.large)
                }

                if !model.transcript.isEmpty || !model.translation.isEmpty {
                    Section("最近一句") {
                        if !model.transcript.isEmpty {
                            Text(model.transcript)
                                .font(.system(.body, design: .rounded))
                        }
                        if !model.translation.isEmpty {
                            Text(model.translation)
                                .font(.system(.body, design: .rounded).weight(.semibold))
                                .foregroundStyle(.blue)
                        }
                    }
                }

                Section("设置") {
                    Toggle("朗读英文（你说中文时）", isOn: $model.speakEnabled)
                }

                Section {
                    Text(model.status)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Verta")
            .modifier(OnDeviceTranslationModifier(direction: model.translationDirection,
                                                  token: model.translationToken))
            .onAppear {
                model.stopPractice()
                if !model.serverRunning { model.startServer() }
            }
        }
    }
}

/// Binds one on-device translation session to the language pair the model
/// currently needs, and hands the session to the shared coordinator.
struct OnDeviceTranslationModifier: ViewModifier {
    let direction: String
    let token: Int

    func body(content: Content) -> some View {
        if #available(iOS 18.0, *) {
            content.modifier(AvailableTranslationModifier(direction: direction, token: token))
        } else {
            content
        }
    }
}

@available(iOS 18.0, *)
private struct AvailableTranslationModifier: ViewModifier {
    let direction: String
    let token: Int
    @State private var configuration: TranslationSession.Configuration?

    private var pair: (String, String) {
        let parts = direction.trimmingCharacters(in: .whitespaces).split(separator: ">")
        guard parts.count == 2 else { return ("zh", "en") }
        return (String(parts[0]), String(parts[1]))
    }

    func body(content: Content) -> some View {
        content
            .onAppear { configure() }
            .onChange(of: token) { _, _ in configure() }
            .translationTask(configuration) { session in
                // The session is only valid inside this closure, so the
                // translator loop runs here for as long as the task lives.
                await AppleTranslator.shared.run(session: session,
                                                 direction: pair.0 + ">" + pair.1)
            }
    }

    private func configure() {
        let (source, target) = pair
        var config = TranslationSession.Configuration(
            source: Locale.Language(identifier: source),
            target: Locale.Language(identifier: target))
        config.invalidate()
        configuration = config
    }
}
