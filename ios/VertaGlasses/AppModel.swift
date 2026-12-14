import Foundation

/// One idea, no modes: listen, decide the language automatically, and route
/// the sentence to the right direction.
///
///  * English heard  → subtitles: English original + Chinese meaning (no TTS)
///  * Chinese spoken → subtitles: English translation (TTS reads it once)
final class AppModel: ObservableObject {

    @Published var status = "idle"
    @Published var clients = 0
    @Published var ip = "?"
    @Published var ips: [String] = []
    @Published var serverRunning = false
    @Published var speechRunning = false
    @Published var transcript = ""
    @Published var translation = ""
    @Published var speakEnabled = true
    @Published var translationDirection = "zh>en"
    @Published var translationToken = 0
    @Published var practiceActive = false
    @Published var practiceTarget = ""
    @Published var practiceResult: Pronunciation.Result?

    private let server = PhoneServer()
    private let speech = SpeechEngine()
    private let translator = Translator()
    private let speaker = Speaker()
    let corpus = CorpusStore()

    private var subId = 0
    private var lastPartial = ""
    private var lastPublishedKey = ""
    private var lastPublishedAt = Date.distantPast
    private var lastFinalBody: [String: Any]?
    private var lastFinalAt = Date.distantPast
    private var lastFinalTTL = 0
    private var silenceTimer: Timer?
    private var generation = 0
    private var lastSpokenOutput = ""
    private var spokenPages: [String] = []
    private var lastSpokenAt = Date.distantPast

    init() {
        let addresses = LocalAddress.ipv4()
        ips = addresses
        ip = LocalAddress.best() ?? addresses.first ?? "?"

        server.onLog = { [weak self] line in
            DispatchQueue.main.async { self?.status = line }
        }
        server.onAdvertURI = { [weak self] uri in
            // Follow the current network: the glasses receive this URI over
            // UDP and retarget themselves, so the URI shown here is what the
            // glasses will actually dial.
            guard let self else { return }
            if let rest = uri.dropFirst("ws://".count).split(separator: "/").first,
               let ip = rest.split(separator: ":").first {
                self.ip = String(ip)
            }
        }
        server.onClients = { [weak self] count in
            DispatchQueue.main.async { self?.clients = count }
        }
        server.onUpgraded = { [weak self] _ in
            // handshake finished: now it is safe to push the current subtitle
            DispatchQueue.main.async { self?.resendLastFinalIfFresh() }
        }
        server.onText = { [weak self] text in
            self?.handle(text)
        }
        speech.onPartial = { [weak self] text in
            self?.speech.noteRecognizerActivity()
            self?.publishPartial(text)
        }
        speech.onState = { [weak self] line in
            DispatchQueue.main.async { self?.status = line }
        }
        translator.onState = { [weak self] line in
            DispatchQueue.main.async { self?.status = line }
        }
        translator.onDirectionNeeded = { [weak self] direction in
            DispatchQueue.main.async {
                guard let self else { return }
                self.translationDirection = direction
                self.translationToken += 1
            }
        }

        // Sentence end = the recognised text stopped changing.  Using the
        // audio level does not work: room noise keeps it high, so nothing was
        // ever finalised and no subtitle reached the glasses.
        silenceTimer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) {
            [weak self] _ in
            guard let self, self.speechRunning else { return }
            if !self.lastPartial.isEmpty {
                if self.speech.secondsSinceTextChange() > 1.2 {
                    self.flushPartial()
                }
            } else if self.speech.hasSpeechSinceReset, self.speech.secondsSinceAudio() > 1.2 {
                self.flushSilentUtterance()
            }
        }
    }

    var uri: String { "ws://\(ip):8765/v1" }

    // MARK: - lifecycle

    func startServer() {
        server.start(port: 8765)
        serverRunning = true
        ips = LocalAddress.ipv4()
        ip = LocalAddress.best() ?? ips.first ?? ip
    }

    func stopServer() {
        server.stop()
        serverRunning = false
    }

    func toggleSpeech() {
        if speechRunning {
            stopPractice()
            flushPartial()
            speech.stop()
            speaker.stop()
            speechRunning = false
        } else {
            speech.releaseForcedLocale()
            speech.start()
            speechRunning = true
        }
    }

    // MARK: - read-aloud practice

    func startPractice() {
        practiceResult = nil
        practiceActive = true
        let target = practiceTarget.trimmingCharacters(in: .whitespacesAndNewlines)
        UserDefaults.standard.set(target, forKey: "practice_target")
        if !speechRunning {
            speech.start()
            speechRunning = true
        }
        speech.forceLocale("en-US")
    }

    func stopPractice() {
        guard practiceActive else { return }
        practiceActive = false
        practiceResult = nil
        speech.releaseForcedLocale()
    }

    func suggestPracticeTarget() -> String {
        if let last = corpus.records.last(where: { $0.direction == "zh>en" }) {
            return last.translation
        }
        if let last = corpus.records.last {
            return last.spokeChinese ? last.translation : last.source
        }
        // Nothing recorded yet: give something to practise.
        return PracticeDefaults.sentences[0]
    }

    func nextPracticeTarget() {
        practiceTarget = PracticeDefaults.next(after: practiceTarget)
    }

    func speak(_ text: String) {
        speaker.speak(text)
    }

    func handleURL(_ url: URL) {
        guard url.scheme == "verta", url.host == "say" else { return }
        let components = URLComponents(url: url, resolvingAgainstBaseURL: false)
        let text = components?.queryItems?.first(where: { $0.name == "text" })?.value ?? ""
        let ttl = Int(components?.queryItems?.first(where: { $0.name == "ttl" })?.value ?? "") ?? 8000
        if !text.isEmpty {
            publishFinal(text, ttl: ttl)
        }
    }

    // MARK: - recognition

    private func publishPartial(_ text: String) {
        guard !text.isEmpty, text != lastPartial else { return }
        lastPartial = text
        DispatchQueue.main.async { self.transcript = text }
    }

    /// Nothing recognised even though there was speech: let the English model
    /// have a go at the buffered audio.
    private func flushSilentUtterance() {
        guard speech.hasSpeechSinceReset else { return }
        let zh = speech.takeUtterance()
        // transcribeEnglish snapshots the audio buffer, which beginUtterance clears.
        speech.transcribeEnglish { [weak self] english in
            DispatchQueue.main.async {
                guard let self else { return }
                let text = english.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !text.isEmpty else { return }
                if self.practiceActive {
                    self.practiceResult = Pronunciation.score(target: self.practiceTarget, heard: text)
                    return
                }
                self.publishFinal(text)
            }
        }
        if practiceActive {
            speech.beginUtterance(locale: "en-US")
        } else {
            speech.beginNextUtterance(defaultLocale: "zh-CN")
        }
        _ = zh
    }

    private func flushPartial() {
        let text = speech.takeUtterance().trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        lastPartial = ""
        if practiceActive {
            UserDefaults.standard.set("practice", forKey: "dbg_route_mode")
            let result = Pronunciation.score(target: practiceTarget, heard: text)
            practiceResult = result
            UserDefaults.standard.set("\(result.score)/100", forKey: "dbg_practice")
            speech.beginUtterance(locale: "en-US")
            return
        }
        UserDefaults.standard.removeObject(forKey: "dbg_route_mode")
        // If the Chinese model produced little or no Chinese, the audio was
        // probably English: re-run the buffered audio through the English
        // model instead of trusting the garbled transcript.
        let cjk = text.unicodeScalars.filter { (0x4E00...0x9FFF).contains($0.value) }.count
        if cjk < 2 {
            speech.transcribeEnglish { [weak self] english in
                DispatchQueue.main.async {
                    guard let self else { return }
                    let trimmed = english.trimmingCharacters(in: .whitespacesAndNewlines)
                    let best = trimmed.split(separator: " ").count >= 2 ? trimmed : text
                    self.publishFinal(best)
                }
            }
            speech.beginNextUtterance(defaultLocale: "zh-CN")
            return
        }
        speech.beginNextUtterance(defaultLocale: "zh-CN")
        publishFinal(text)
    }

    private func publishFinal(_ text: String, ttl: Int = 8000) {
        let source = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !source.isEmpty else { return }
        let key = TextUtils.normalize(source)
        if key == lastPublishedKey, Date().timeIntervalSince(lastPublishedAt) < 6 {
            return
        }

        let isEnglish = TextUtils.looksLikeEnglish(source)
        let original = source
        // Recognise the next sentence in the language just seen.  Never
        // restart here directly: an async English result would wipe audio of
        // the sentence the user is already speaking.
        speech.setLocaleForNext(isEnglish ? "en-US" : "zh-CN")

        lastPublishedKey = key
        lastPublishedAt = Date()
        lastPartial = ""
        UserDefaults.standard.set(
            "text=\(source) | dir=\(isEnglish ? "en->zh" : "zh->en")",
            forKey: "dbg_verdict")
        var history = UserDefaults.standard.stringArray(forKey: "dbg_history") ?? []
        history.append("\(isEnglish ? "EN" : "ZH") | \(original)")
        if history.count > 20 { history.removeFirst(history.count - 20) }
        UserDefaults.standard.set(history, forKey: "dbg_history")

        DispatchQueue.main.async { self.transcript = original }
        let from = isEnglish ? "en" : "zh"
        let to = isEnglish ? "zh" : "en"
        let chunks = TextUtils.splitSentences(original, maxLength: 40)
        generation += 1
        let gen = generation
        translateChunks(chunks, index: 0, from: from, to: to, ttl: ttl, generation: gen)
    }

    /// Translate one sentence at a time: a long paragraph becomes a series of
    /// short subtitles (the glasses hold three lines) and the TTS reads each
    /// English sentence as soon as it is ready.
    private func translateChunks(_ chunks: [String], index: Int, from: String, to: String,
                                 ttl: Int, generation gen: Int, attempt: Int = 0) {
        guard gen == generation, index < chunks.count else { return }
        let chunk = chunks[index]
        let direction = "\(from)>\(to)"
        translator.translate(chunk, from: from, to: to) { [weak self] output in
            guard let self, gen == self.generation else { return }
            guard TextUtils.isTranslated(output, from: chunk, target: to) else {
                UserDefaults.standard.set("untranslated: \(output)", forKey: "dbg_untranslated")
                if attempt < 2 {
                    // one immediate retry: the first call sometimes hits a
                    // not-yet-ready session after a direction change
                    self.translateChunks(chunks, index: index, from: from, to: to,
                                         ttl: ttl, generation: gen, attempt: attempt + 1)
                } else {
                    DispatchQueue.main.async { self.status = "这句没翻译成功，已跳过" }
                    self.translateChunks(chunks, index: index + 1, from: from, to: to,
                                         ttl: ttl, generation: gen)
                }
                return
            }
            self.translation = output
            let ident = self.subId
            var body: [String: Any] = [
                "v": 1, "t": "sub", "id": ident, "k": "final",
                "txt": output, "ttl": ttl,
            ]
            if from == "en" { body["src"] = chunk }   // English original above the meaning
            self.lastFinalBody = body
            self.lastFinalAt = Date()
            self.lastFinalTTL = ttl
            self.subId += 1
            UserDefaults.standard.set(output, forKey: "dbg_final")
            if output != chunk {
                self.corpus.add(source: chunk, translation: output, direction: direction)
            }
            // With the 3/4-size subtitle font the glasses' safe area holds
            // 3 lines x 16 cells; pages of 2 lines leave room for the source
            // line, so a long sentence is paged instead of cut down to its tail.
            let pages = TextUtils.paginate(output, cellsPerLine: 16, lines: 2)
            self.sendPages(pages, ident: ident, ttl: ttl, generation: gen)
            if from == "zh" { self.spokenPages = [] }
            self.translateChunks(chunks, index: index + 1, from: from, to: to,
                                 ttl: ttl, generation: gen)
        }
    }

    /// Send the translated sentence page by page: earlier pages replace each
    /// other in place (`partial`), the last one is the `final` that expires.
    private func sendPages(_ pages: [String], ident: Int, ttl: Int, generation gen: Int) {
        guard !pages.isEmpty else { return }
        var elapsed = 0.0
        let delays: [Double] = pages.enumerated().map { index, page in
            if index > 0 { elapsed += TextUtils.pageSeconds(for: pages[index - 1]) }
            return elapsed
        }
        for (index, page) in pages.enumerated() {
            let isLast = index == pages.count - 1
            let delay = delays[index]
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                guard let self, gen == self.generation else { return }
                var body: [String: Any] = [
                    "v": 1, "t": "sub", "id": ident,
                    "k": isLast ? "final" : "partial",
                    "txt": page, "ttl": ttl,
                ]
                if isLast { body["src"] = "" }
                self.server.send(self.ndjson(body))
                // Audio follows the same pages, so long sentences stay in sync
                // with the glasses instead of being read out in one go.
                if self.speakEnabled, self.practiceActive == false {
                    self.speaker.enqueue(page)
                }
            }
        }
    }

    private func resendLastFinalIfFresh() {
        guard let body = lastFinalBody else { return }
        let age = Int(Date().timeIntervalSince(lastFinalAt) * 1000)
        let remaining = lastFinalTTL - age
        guard remaining > 1000 else { return }
        var copy = body
        copy["ttl"] = remaining
        server.send(ndjson(copy))
    }

    // MARK: - inbound from the glasses

    private func handle(_ text: String) {
        guard let data = text.data(using: .utf8),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let kind = object["t"] as? String else { return }

        switch kind {
        case "hello":
            server.send(ndjson(["v": 1, "t": "hello_ack", "seq": object["seq"] ?? 0]))
        case "ping":
            server.send(ndjson(["v": 1, "t": "pong", "ts": object["ts"] ?? 0]))
        case "status":
            DispatchQueue.main.async {
                self.status = "眼镜 电量=\(object["battery"] ?? "-") 信号=\(object["rssi"] ?? "-")"
            }
        default:
            break
        }
    }

    private func ndjson(_ object: [String: Any]) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: object),
              let text = String(data: data, encoding: .utf8) else { return "" }
        return text + "\n"
    }
}
