import AVFoundation
import Foundation
import Speech

/// Single-recogniser streaming with an adaptive locale.
///
/// The on-device recogniser allows only **one** active task, so running a
/// zh-CN and an en-US task at the same time silently kills both.  Instead we
/// run exactly one task and switch its locale based on what the last sentence
/// turned out to be: Chinese → zh-CN, English → en-US.  A watchdog reverts to
/// zh-CN if the English model hears speech but produces nothing (which is what
/// happens when the user speaks Chinese while the en model is active).
///
/// The audio engine and its tap stay alive for the whole session; only the
/// recognition task is replaced, so no audio is lost and long sentences
/// accumulate across task restarts.
final class SpeechEngine {

    private let engine = AVAudioEngine()
    private var recognizer: SFSpeechRecognizer?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?

    private var want = false
    private var running = false
    private var tapInstalled = false
    private var restartWork: DispatchWorkItem?
    private var routeObserver: NSObjectProtocol?
    private var watchdog: Timer?

    private var committed = ""
    private var live = ""
    private var lastVoiceAt = Date()
    private var buffer: [Float] = []
    private var bufferFormat: AVAudioFormat?
    private var speechSinceReset = false
    private var lastTextAt = Date()
    private var lastTextChangeAt = Date()
    private var handlingRouteChange = false
    private var forcedLocale = false

    private(set) var locale = "zh-CN"

    var onPartial: ((String) -> Void)?
    var onState: ((String) -> Void)?

    /// Everything recognised for the current sentence so far.
    var liveText: String { committed + live }

    func secondsSinceVoice() -> TimeInterval { Date().timeIntervalSince(lastVoiceAt) }
    func secondsSinceText() -> TimeInterval { Date().timeIntervalSince(lastTextAt) }
    func secondsSinceAudio() -> TimeInterval { Date().timeIntervalSince(lastVoiceAt) }

    /// How long the recognised text has been stable.  This is the reliable
    /// "the sentence ended" signal: a noisy room keeps the audio level above
    /// any threshold, but the text stops changing once the speaker stops.
    func secondsSinceTextChange() -> TimeInterval {
        Date().timeIntervalSince(lastTextChangeAt)
    }

    func noteRecognizerActivity() {
        lastVoiceAt = Date()
        lastTextAt = Date()
    }

    // MARK: - lifecycle

    func start() {
        for key in ["dbg_primary_text", "dbg_primary_error", "dbg_route_change", "dbg_input"] {
            UserDefaults.standard.removeObject(forKey: key)
        }
        observeRouteChanges()
        startWatchdog()
        guard !want else { return }
        want = true
        running = true
        SFSpeechRecognizer.requestAuthorization { [weak self] status in
            DispatchQueue.main.async {
                guard status == .authorized else {
                    self?.want = false
                    self?.running = false
                    self?.onState?("语音识别权限被拒绝")
                    return
                }
                self?.begin()
            }
        }
    }

    func stop() {
        want = false
        running = false
        teardown()
        onState?("已停止")
    }

    func pause() {
        guard want, running else { return }
        running = false
        teardown()
    }

    func resume() {
        guard want, !running else { return }
        running = true
        begin()
    }

    /// Hand over the finished sentence.  Starting the next one is a separate
    /// call so the recogniser is restarted exactly once (two restarts in a row
    /// drop audio and truncate long sentences).
    func takeUtterance() -> String {
        let text = liveText
        committed = ""
        live = ""
        return text
    }

    /// Whether any speech was captured since the last utterance boundary.
    var hasSpeechSinceReset: Bool { speechSinceReset }

    /// Re-run the buffered audio through the English model.  This replaces the
    /// old "switch locale while listening" trick, which could get stuck: the
    /// English model turns Chinese into plausible-looking words, so the text
    /// kept changing and the switch never reverted.
    func transcribeEnglish(completion: @escaping (String) -> Void) {
        let samples = buffer
        let format = bufferFormat
        guard !samples.isEmpty, let format,
              let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US")),
              recognizer.isAvailable else {
            completion("")
            return
        }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = false
        if recognizer.supportsOnDeviceRecognition {
            request.requiresOnDeviceRecognition = true
        }
        if let pcm = AVAudioPCMBuffer(pcmFormat: format,
                                      frameCapacity: AVAudioFrameCount(samples.count)) {
            pcm.frameLength = AVAudioFrameCount(samples.count)
            samples.withUnsafeBufferPointer { src in
                if let dst = pcm.floatChannelData?[0], let base = src.baseAddress {
                    dst.update(from: base, count: samples.count)
                }
            }
            request.append(pcm)
        }
        request.endAudio()

        var finished = false
        let task = recognizer.recognitionTask(with: request) { result, error in
            guard !finished else { return }
            if let result, result.isFinal {
                finished = true
                completion(result.bestTranscription.formattedString)
            } else if error != nil {
                finished = true
                completion("")
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
            guard !finished else { return }
            finished = true
            task.cancel()
            completion("")
        }
    }

    /// Begin the next sentence, switching language if needed.
    func beginUtterance(locale newLocale: String) {
        buffer.removeAll(keepingCapacity: true)
        speechSinceReset = false
        locale = newLocale
        UserDefaults.standard.set(locale, forKey: "dbg_locale")
        committed = ""
        live = ""
        lastTextChangeAt = Date()
        guard want, running else { return }
        restartTask()
    }

    /// Use this locale for the next sentence.
    func setLocale(_ identifier: String) {
        guard identifier != locale else { return }
        locale = identifier
        UserDefaults.standard.set(locale, forKey: "dbg_locale")
        guard want, running else { return }
        committed = ""
        live = ""
        restartTask()
    }

    func resetUtterance() {
        committed = ""
        live = ""
        guard want, running else { return }
        restartTask()
    }

    // MARK: - watchdog

    /// The recogniser language is never switched while listening any more.
    /// English audio is handled after the utterance by re-running the buffered
    /// audio through the English model (`transcribeEnglish`), which cannot get
    /// stuck the way the old flip-flop watchdog did.
    private func startWatchdog() {
        watchdog?.invalidate()
        watchdog = nil
    }

    /// Pin the language (used by read-aloud practice).
    func forceLocale(_ identifier: String) {
        forcedLocale = true
        setLocale(identifier)
    }

    func releaseForcedLocale() {
        forcedLocale = false
        // Always come back to Chinese: a pinned English locale would make the
        // app look like it "cannot recognise Chinese any more".
        setLocale("zh-CN")
    }

    // MARK: - audio

    private func teardown() {
        restartWork?.cancel()
        restartWork = nil
        request?.endAudio()
        task?.cancel()
        request = nil
        task = nil
        live = ""
        engine.stop()
        if tapInstalled {
            engine.inputNode.removeTap(onBus: 0)
            tapInstalled = false
        }
    }

    private func begin() {
        guard running else { return }
        if !tapInstalled {
            guard prepareAudio() else { return }
        }
        startTask()
        onState?("聆听中")
    }

    private func prepareAudio() -> Bool {
        let session = AVAudioSession.sharedInstance()
        do {
            try session.setCategory(.playAndRecord, mode: .default,
                                    options: [.allowBluetooth, .allowBluetoothA2DP,
                                              .defaultToSpeaker])
            try session.setActive(true, options: .notifyOthersOnDeactivation)
            // The headset microphone is narrowband; the phone array is far
            // more accurate.  Output still goes to the headset.
            if let phone = session.availableInputs?.first(where: { $0.portType == .builtInMic }) {
                try? session.setPreferredInput(phone)
            }
            UserDefaults.standard.set(
                session.currentRoute.inputs.map { $0.portType.rawValue }.joined(separator: ","),
                forKey: "dbg_input")
        } catch {
            onState?("音频会话：\(error.localizedDescription)")
            running = false
            return false
        }

        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.channelCount > 0 else {
            onState?("没有麦克风输入")
            running = false
            return false
        }
        lastVoiceAt = Date()
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
            guard let self else { return }
            self.request?.append(buffer)
            if let channel = buffer.floatChannelData?[0] {
                let frames = Int(buffer.frameLength)
                var sum: Float = 0
                for i in 0..<frames { sum += channel[i] * channel[i] }
                let rms = (sum / Float(max(frames, 1))).squareRoot()
                if rms > 0.004 {
                    self.lastVoiceAt = Date()
                    self.speechSinceReset = true
                }
                // keep the last ~8 s so the sentence can be re-run through the
                // other language model when the first guess was wrong
                self.bufferFormat = format
                let limit = Int(format.sampleRate * 8)
                if self.buffer.count + frames > limit {
                    self.buffer.removeFirst(min(self.buffer.count, self.buffer.count + frames - limit))
                }
                self.buffer.append(contentsOf: UnsafeBufferPointer(start: channel, count: frames))
            }
        }
        tapInstalled = true
        engine.prepare()
        do {
            try engine.start()
        } catch {
            onState?("音频引擎：\(error.localizedDescription)")
            running = false
            return false
        }
        return true
    }

    // MARK: - recognition task

    private func startTask() {
        recognizer = SFSpeechRecognizer(locale: Locale(identifier: locale))
        guard let recognizer, recognizer.isAvailable else {
            onState?("识别器不可用")
            running = false
            return
        }
        UserDefaults.standard.set(
            "locale=\(locale) onDevice=\(recognizer.supportsOnDeviceRecognition)",
            forKey: "dbg_engine")

        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.taskHint = .dictation
        request.addsPunctuation = true
        // On-device only: no network, no server quota.  Supported for both
        // zh-CN and en-US on current iOS.
        if recognizer.supportsOnDeviceRecognition {
            request.requiresOnDeviceRecognition = true
        }
        self.request = request

        task = recognizer.recognitionTask(with: request) { [weak self] result, error in
            guard let self else { return }
            if let result {
                let newText = result.bestTranscription.formattedString
                if newText != self.live {
                    self.live = newText
                    self.lastTextChangeAt = Date()
                }
                self.noteRecognizerActivity()
                let full = self.committed + self.live
                UserDefaults.standard.set(full, forKey: "dbg_primary_text")
                DispatchQueue.main.async { self.onPartial?(full) }
                if result.isFinal {
                    self.commitAndRestart()
                    return
                }
            }
            if let error {
                UserDefaults.standard.set(error.localizedDescription, forKey: "dbg_primary_error")
                self.commitAndRestart()
            }
        }
    }

    /// Keep the recognised text, then continue with a fresh task on the same
    /// running audio engine.
    private func commitAndRestart() {
        committed += live
        live = ""
        request?.endAudio()
        request = nil
        task?.cancel()
        task = nil
        scheduleRestart()
    }

    private func scheduleRestart() {
        guard want, running, restartWork == nil else { return }
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.restartWork = nil
            guard self.want, self.running else { return }
            self.startTask()
        }
        restartWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15, execute: work)
    }

    private func restartTask() {
        request?.endAudio()
        request = nil
        task?.cancel()
        task = nil
        guard want, running else { return }
        startTask()
    }

    // MARK: - route changes

    private func observeRouteChanges() {
        guard routeObserver == nil else { return }
        routeObserver = NotificationCenter.default.addObserver(
            forName: AVAudioSession.routeChangeNotification,
            object: nil, queue: .main) { [weak self] note in
            self?.handleRouteChange(note)
        }
    }

    private func handleRouteChange(_ note: Notification) {
        guard want, !handlingRouteChange else { return }
        let raw = (note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt) ?? 0
        guard let reason = AVAudioSession.RouteChangeReason(rawValue: raw) else { return }
        // Never react to `.categoryChange`/`.override`: they are produced by
        // our own setCategory()/setPreferredInput() and would loop forever
        // (begin → setCategory → route change → teardown → begin …), which
        // leaves the recogniser with no audio at all.
        guard reason == .newDeviceAvailable || reason == .oldDeviceUnavailable
                || reason == .routeConfigurationChange else { return }
        handlingRouteChange = true
        UserDefaults.standard.set("route \(reason.rawValue)", forKey: "dbg_route_change")
        // Keep the text so far; rebuild the engine on the new route.
        committed += live
        live = ""
        teardown()
        running = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self else { return }
            self.handlingRouteChange = false
            guard self.want else { return }
            self.begin()
        }
    }
}
