import AVFoundation
import Foundation
import Speech

/// Single-recogniser streaming with an adaptive locale.
///
/// The on-device recogniser allows only **one** active task, so running a
/// zh-CN and an en-US task at the same time silently kills both.  Instead we
/// run exactly one task and switch its locale based on what the last sentence
/// turned out to be: Chinese → zh-CN, English → en-US.
///
/// The audio engine and its tap stay alive for the whole session; only the
/// recognition task is replaced, so no audio is lost and long sentences
/// accumulate across task restarts.
final class SpeechEngine {

    private var engine = AVAudioEngine()
    private var recognizer: SFSpeechRecognizer?
    private var recognizerLocale = ""
    private lazy var englishRecognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
    private var task: SFSpeechRecognitionTask?
    private var taskGeneration = 0
    private var taskStartedAt = Date()
    private var taskOnDevice = true

    private var want = false
    private var running = false
    private var tapInstalled = false
    private var restartWork: DispatchWorkItem?
    private var observers: [NSObjectProtocol] = []
    private var watchdog: Timer?

    private var committed = ""
    private var live = ""
    private var lastTextAt = Date()
    private var lastTextChangeAt = Date()
    private var handlingRouteChange = false
    private var forcedLocale = false
    private var pendingLocale: String?
    private(set) var echoGuard = false

    // Shared with the realtime audio tap: only touch under `lock`.
    private let lock = NSLock()
    private var sharedRequest: SFSpeechAudioBufferRecognitionRequest?
    private var ring = SampleRing(capacity: 0)
    private var ringFormat: AVAudioFormat?
    private var sharedLastVoiceAt = Date()
    private var sharedSpeechSinceReset = false
    private var sharedMuted = false

    private(set) var locale = "zh-CN"

    var onPartial: ((String) -> Void)?
    var onState: ((String) -> Void)?

    /// Everything recognised for the current sentence so far.
    var liveText: String { committed + live }

    private var request: SFSpeechAudioBufferRecognitionRequest? {
        get { lock.lock(); defer { lock.unlock() }; return sharedRequest }
        set { lock.lock(); sharedRequest = newValue; lock.unlock() }
    }

    private var lastVoiceAt: Date {
        get { lock.lock(); defer { lock.unlock() }; return sharedLastVoiceAt }
        set { lock.lock(); sharedLastVoiceAt = newValue; lock.unlock() }
    }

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
        observeSession()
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
        watchdog?.invalidate()
        watchdog = nil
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
    var hasSpeechSinceReset: Bool {
        lock.lock(); defer { lock.unlock() }
        return sharedSpeechSinceReset
    }

    /// Re-run the buffered audio through the English model.  This replaces the
    /// old "switch locale while listening" trick, which could get stuck: the
    /// English model turns Chinese into plausible-looking words, so the text
    /// kept changing and the switch never reverted.
    func transcribeEnglish(completion: @escaping (String) -> Void) {
        lock.lock()
        let samples = ring.snapshot()
        let format = ringFormat
        lock.unlock()
        guard !samples.isEmpty, let format,
              let recognizer = englishRecognizer,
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
        pendingLocale = nil
        locale = newLocale
        resetUtteranceState()
        guard want, running else { return }
        restartTask()
    }

    /// Begin the next sentence in the locale a late result asked for, if any.
    func beginNextUtterance(defaultLocale: String) {
        beginUtterance(locale: pendingLocale ?? defaultLocale)
    }

    /// A result for an earlier sentence arrived late: switch now only if
    /// nothing is being captured, otherwise at the next utterance boundary.
    func setLocaleForNext(_ identifier: String) {
        guard !forcedLocale else { return }
        guard identifier != locale else {
            pendingLocale = nil
            return
        }
        if liveText.isEmpty && !hasSpeechSinceReset {
            beginUtterance(locale: identifier)
        } else {
            pendingLocale = identifier
        }
    }

    /// Use this locale for the next sentence.
    func setLocale(_ identifier: String) {
        pendingLocale = nil
        guard identifier != locale else { return }
        locale = identifier
        guard want, running else { return }
        committed = ""
        live = ""
        restartTask()
    }

    /// Drop the current utterance (text and buffered audio) and restart.
    func resetUtterance() {
        resetUtteranceState()
        guard want, running else { return }
        restartTask()
    }

    /// While the phone itself is talking, ignore what the microphone hears;
    /// when it stops, discard the echo and start a clean utterance.
    func setEchoGuard(_ on: Bool) {
        guard on != echoGuard else { return }
        echoGuard = on
        lock.lock()
        sharedMuted = on
        lock.unlock()
        if !on { resetUtterance() }
    }

    private func resetUtteranceState() {
        lock.lock()
        ring.removeAll()
        sharedSpeechSinceReset = false
        lock.unlock()
        committed = ""
        live = ""
        lastTextChangeAt = Date()
    }

    // MARK: - watchdog

    /// Server-based recognition stops after about a minute, so a long session
    /// rotates the task at a pause.  On-device recognition has no such limit.
    private func startWatchdog() {
        watchdog?.invalidate()
        let timer = Timer(timeInterval: 1.0, repeats: true) { [weak self] _ in
            self?.rotateIfNeeded()
        }
        RunLoop.main.add(timer, forMode: .common)
        watchdog = timer
    }

    private func rotateIfNeeded() {
        guard want, running, task != nil, !taskOnDevice, restartWork == nil, !echoGuard,
              Date().timeIntervalSince(taskStartedAt) > 50,
              secondsSinceAudio() > 0.4 else { return }
        let oldRequest = request
        let oldTask = task
        committed += live
        live = ""
        // The new request takes over the tap before the old one ends: no gap.
        startTask()
        oldRequest?.endAudio()
        oldTask?.cancel()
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

    private func invalidateTask() {
        taskGeneration += 1
        let oldRequest = request
        request = nil
        oldRequest?.endAudio()
        task?.cancel()
        task = nil
    }

    private func teardown() {
        restartWork?.cancel()
        restartWork = nil
        invalidateTask()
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
        lock.lock()
        // keep the last ~8 s so the sentence can be re-run through the
        // other language model when the first guess was wrong
        if ringFormat?.sampleRate != format.sampleRate {
            ring = SampleRing(capacity: Int(format.sampleRate * 8))
        }
        ringFormat = format
        sharedLastVoiceAt = Date()
        lock.unlock()
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
            self?.ingest(buffer)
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

    /// Runs on the realtime audio thread.
    private func ingest(_ buffer: AVAudioPCMBuffer) {
        var rms: Float = 0
        let channel = buffer.floatChannelData?[0]
        let frames = Int(buffer.frameLength)
        if let channel {
            var sum: Float = 0
            for i in 0..<frames { sum += channel[i] * channel[i] }
            rms = (sum / Float(max(frames, 1))).squareRoot()
        }
        lock.lock()
        let target = sharedRequest
        if !sharedMuted, let channel {
            if rms > 0.004 {
                sharedLastVoiceAt = Date()
                sharedSpeechSinceReset = true
            }
            ring.append(UnsafeBufferPointer(start: channel, count: frames))
        }
        lock.unlock()
        target?.append(buffer)
    }

    // MARK: - recognition task

    private func startTask() {
        if recognizer == nil || recognizerLocale != locale {
            recognizer = SFSpeechRecognizer(locale: Locale(identifier: locale))
            recognizerLocale = locale
        }
        guard let recognizer, recognizer.isAvailable else {
            onState?("识别器不可用")
            running = false
            return
        }

        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.taskHint = .dictation
        request.addsPunctuation = true
        // On-device only: no network, no server quota.  Supported for both
        // zh-CN and en-US on current iOS.
        taskOnDevice = recognizer.supportsOnDeviceRecognition
        if taskOnDevice {
            request.requiresOnDeviceRecognition = true
        }
        taskGeneration += 1
        let generation = taskGeneration
        self.request = request
        taskStartedAt = Date()

        task = recognizer.recognitionTask(with: request) { [weak self] result, error in
            // A cancelled task keeps calling back: never let it touch the new one.
            guard let self, generation == self.taskGeneration else { return }
            let ended = (result?.isFinal ?? false) || error != nil
            if let result, !self.echoGuard {
                let newText = result.bestTranscription.formattedString
                if newText != self.live {
                    self.live = newText
                    self.lastTextChangeAt = Date()
                }
                self.noteRecognizerActivity()
                let full = self.committed + self.live
                DispatchQueue.main.async { self.onPartial?(full) }
            }
            if ended {
                if self.echoGuard { self.live = "" }
                self.commitAndRestart()
            }
        }
    }

    /// Keep the recognised text, then continue with a fresh task on the same
    /// running audio engine.
    private func commitAndRestart() {
        committed += live
        live = ""
        invalidateTask()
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
        restartWork?.cancel()
        restartWork = nil
        invalidateTask()
        guard want, running else { return }
        startTask()
    }

    // MARK: - audio session events

    private func observeSession() {
        guard observers.isEmpty else { return }
        let center = NotificationCenter.default
        observers.append(center.addObserver(
            forName: AVAudioSession.routeChangeNotification,
            object: nil, queue: .main) { [weak self] note in
            self?.handleRouteChange(note)
        })
        observers.append(center.addObserver(
            forName: AVAudioSession.interruptionNotification,
            object: nil, queue: .main) { [weak self] note in
            self?.handleInterruption(note)
        })
        observers.append(center.addObserver(
            forName: AVAudioSession.mediaServicesWereResetNotification,
            object: nil, queue: .main) { [weak self] _ in
            self?.handleMediaServicesReset()
        })
    }

    private func handleInterruption(_ note: Notification) {
        let raw = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt) ?? 0
        guard let type = AVAudioSession.InterruptionType(rawValue: raw) else { return }
        switch type {
        case .began:
            committed += live
            pause()
            onState?("音频被打断")
        case .ended:
            resume()
        @unknown default:
            break
        }
    }

    /// The media server restarted: every audio object is invalid, so build a
    /// new engine and tap.
    private func handleMediaServicesReset() {
        guard want else { return }
        restartWork?.cancel()
        restartWork = nil
        invalidateTask()
        committed += live
        live = ""
        tapInstalled = false
        engine = AVAudioEngine()
        running = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self, self.want, self.running else { return }
            self.begin()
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
