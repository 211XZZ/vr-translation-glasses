import Foundation

/// Translation is fully on-device (Apple Translation, iOS 18+).
/// Direction follows what was heard: Chinese -> English, English -> Chinese.
final class Translator {

    var onState: ((String) -> Void)?
    var onDirectionNeeded: ((String) -> Void)?

    init() {
        if #available(iOS 18.0, *) {
            AppleTranslator.shared.onDirectionNeeded = { [weak self] direction in
                DispatchQueue.main.async { self?.onDirectionNeeded?(direction) }
            }
        }
    }

    func translate(_ text: String, from: String, to: String,
                   completion: @escaping (String) -> Void) {
        guard #available(iOS 18.0, *) else {
            completion(text)
            return
        }
        AppleTranslator.shared.translate(text, from: from, to: to, completion: completion)
    }
}
