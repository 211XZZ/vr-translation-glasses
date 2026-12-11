import Foundation
import Translation

/// Drives Apple's on-device translator.
///
/// **A `TranslationSession` is only valid inside the `translationTask`
/// closure.**  Storing it and calling it later traps inside the Translation
/// framework (SIGTRAP), so instead the closure hands us the session and we
/// keep translating queued sentences *inside* it for as long as the task
/// lives.  A language-pair change ends the loop and asks the view to
/// re-configure.
@available(iOS 18.0, *)
final class AppleTranslator {

    static let shared = AppleTranslator()

    final class Job {
        let id = UUID()
        var completed = false
        var retried = false
        let text: String
        let from: String
        let to: String
        let done: (String) -> Void
        init(text: String, from: String, to: String, done: @escaping (String) -> Void) {
            self.text = text
            self.from = from
            self.to = to
            self.done = done
        }
    }

    private let lock = NSLock()
    private var preparedDirection = ""
    private var queue: [Job] = []
    private var activeDirection: String?
    private var runnerHeartbeat = Date.distantPast
    private var waiter: CheckedContinuation<Void, Never>?

    /// Called when queued work needs a different language pair.
    var onDirectionNeeded: ((String) -> Void)?

    func translate(_ text: String, from: String, to: String,
                   completion: @escaping (String) -> Void) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            completion("")
            return
        }
        let job = Job(text: trimmed, from: from, to: to, done: completion)
        lock.lock()
        queue.append(job)
        // A runner only counts if it checked in recently: a task that was
        // cancelled can leave `activeDirection` set, and then nobody consumes
        // the queue and the subtitle never appears.
        let alive = activeDirection != nil && Date().timeIntervalSince(runnerHeartbeat) < 2
        let active = alive ? activeDirection : nil
        lock.unlock()
        wake()

        let direction = "\(from)>\(to)"
        if active != direction {
            onDirectionNeeded?(direction)
        }

        // Guarantee a subtitle even if the translation engine stalls.  The
        // job may already be in flight (prepareTranslation can block for a
        // long time when the language pack is missing), so completion is
        // guarded by a flag rather than by queue membership.
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self] in
            guard let self else { return }
            self.lock.lock()
            if let index = self.queue.firstIndex(where: { $0.id == job.id }) {
                self.queue.remove(at: index)
            }
            let shouldEmit = !job.completed
            job.completed = true
            self.lock.unlock()
            if shouldEmit {
                DispatchQueue.main.async { job.done(job.text) }
            }
        }
    }

    /// Call `done` at most once per job.
    private func finish(_ job: Job, text: String) {
        lock.lock()
        let shouldEmit = !job.completed
        job.completed = true
        lock.unlock()
        guard shouldEmit else { return }
        DispatchQueue.main.async { job.done(text) }
    }

    private func wake() {
        lock.lock()
        let pending = waiter
        waiter = nil
        lock.unlock()
        pending?.resume()
    }

    /// Sleep until a job is queued, the task is cancelled, or 1 s passes
    /// (the periodic wake keeps the heartbeat fresh).
    private func waitForWork() async {
        await withTaskCancellationHandler {
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                lock.lock()
                if !queue.isEmpty || Task.isCancelled {
                    lock.unlock()
                    continuation.resume()
                    return
                }
                let previous = waiter
                waiter = continuation
                lock.unlock()
                previous?.resume()
                DispatchQueue.global().asyncAfter(deadline: .now() + 1) { [weak self] in
                    self?.wake()
                }
            }
        } onCancel: {
            wake()
        }
    }

    /// Runs inside `translationTask`; loops until the task is cancelled.
    func run(session: TranslationSession, direction: String) async {
        lock.lock()
        // Keep preparedDirection across sessions: resetting it here made every
        // session re-run prepareTranslation(), which is slow enough to blow the
        // timeout on long sentences.
        activeDirection = direction
        runnerHeartbeat = Date()
        lock.unlock()
        defer {
            lock.lock()
            if activeDirection == direction { activeDirection = nil }
            lock.unlock()
        }

        while !Task.isCancelled {
            lock.lock()
            runnerHeartbeat = Date()
            let index = queue.firstIndex { "\($0.from)>\($0.to)" == direction }
            let nextOther = queue.first { "\($0.from)>\($0.to)" != direction }
            var job: Job?
            if let index {
                job = queue.remove(at: index)
            }
            lock.unlock()

            if let job {
                await perform(session: session, job: job, direction: direction)
                continue
            }
            if let other = nextOther {
                // a sentence in the other language is waiting: re-configure
                onDirectionNeeded?("\(other.from)>\(other.to)")
                return
            }
            await waitForWork()
        }
    }

    private func perform(session: TranslationSession, job: Job, direction: String) async {
        do {
            // prepareTranslation downloads/loads the pair; doing it per job
            // blew the 6 s budget and every sentence fell back to source text.
            lock.lock()
            let needsPrepare = preparedDirection != direction
            lock.unlock()
            if needsPrepare {
                try await session.prepareTranslation()
                lock.lock()
                preparedDirection = direction
                lock.unlock()
            }
            let response = try await session.translate(job.text)
            let clean = response.targetText.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !clean.isEmpty else {
                throw NSError(domain: "apple-translate", code: 2,
                              userInfo: [NSLocalizedDescriptionKey: "empty translation"])
            }
            finish(job, text: clean)
        } catch {
            // The on-device engine occasionally drops its session.  Rebuild it
            // once and try again before falling back to the source text.
            if !job.retried {
                job.retried = true
                lock.lock()
                queue.insert(job, at: 0)
                preparedDirection = ""
                lock.unlock()
                onDirectionNeeded?(direction)
                return
            }
            finish(job, text: job.text)
        }
    }
}
