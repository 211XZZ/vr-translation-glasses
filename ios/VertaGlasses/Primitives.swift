import Foundation

/// Fixed-capacity ring of audio samples.  Not thread-safe: the owner guards
/// it with a lock.  `append` never allocates, so it is safe on the audio thread.
struct SampleRing {
    let capacity: Int
    private var storage: [Float]
    private var head = 0
    private(set) var count = 0

    init(capacity: Int) {
        self.capacity = max(0, capacity)
        storage = [Float](repeating: 0, count: self.capacity)
    }

    mutating func append(_ samples: UnsafeBufferPointer<Float>) {
        guard capacity > 0, !samples.isEmpty else { return }
        let source = samples.count > capacity
            ? UnsafeBufferPointer(rebasing: samples.suffix(capacity)) : samples
        guard let base = source.baseAddress else { return }
        let n = source.count
        let start = head
        let cap = capacity
        storage.withUnsafeMutableBufferPointer { dst in
            guard let out = dst.baseAddress else { return }
            let first = min(n, cap - start)
            (out + start).update(from: base, count: first)
            if n > first { out.update(from: base + first, count: n - first) }
        }
        head = (head + n) % capacity
        count = min(capacity, count + n)
    }

    mutating func append(contentsOf samples: [Float]) {
        samples.withUnsafeBufferPointer { append($0) }
    }

    mutating func removeAll() {
        head = 0
        count = 0
    }

    /// Oldest sample first.
    func snapshot() -> [Float] {
        guard count > 0 else { return [] }
        let start = (head - count + capacity) % capacity
        if start + count <= capacity { return Array(storage[start..<start + count]) }
        return Array(storage[start..<capacity]) + Array(storage[0..<(start + count - capacity)])
    }
}

/// Small least-recently-used cache.  Not thread-safe.
final class LRUCache<Key: Hashable, Value> {
    let capacity: Int
    private var entries: [Key: (value: Value, tick: UInt64)] = [:]
    private var tick: UInt64 = 0

    init(capacity: Int) {
        self.capacity = max(1, capacity)
    }

    var count: Int { entries.count }

    func value(for key: Key) -> Value? {
        guard let entry = entries[key] else { return nil }
        tick += 1
        entries[key] = (entry.value, tick)
        return entry.value
    }

    func set(_ value: Value, for key: Key) {
        tick += 1
        entries[key] = (value, tick)
        if entries.count > capacity,
           let oldest = entries.min(by: { $0.value.tick < $1.value.tick })?.key {
            entries.removeValue(forKey: oldest)
        }
    }
}

/// RFC 6455 framing for the glasses' WebSocket connection.
enum WebSocketFrameParser {

    enum Result: Equatable {
        case incomplete
        case violation
        case frame(opcode: UInt8, payload: [UInt8], next: Int)
    }

    /// Index of the `\r\n\r\n` that ends the HTTP header, scanning from `start`.
    static func headerEnd(in bytes: [UInt8], from start: Int = 0) -> Int? {
        var i = max(0, start)
        while i + 3 < bytes.count {
            if bytes[i] == 13, bytes[i + 1] == 10, bytes[i + 2] == 13, bytes[i + 3] == 10 {
                return i
            }
            i += 1
        }
        return nil
    }

    /// Parse one frame starting at `start`.  Oversized frames are a violation.
    static func parse(_ bytes: [UInt8], at start: Int, maxPayload: Int) -> Result {
        guard start >= 0, bytes.count - start >= 2 else { return .incomplete }
        let b0 = bytes[start]
        let b1 = bytes[start + 1]
        let opcode = b0 & 0x0F
        let masked = (b1 & 0x80) != 0
        var length = UInt64(b1 & 0x7F)
        var offset = start + 2
        if length == 126 {
            guard bytes.count >= offset + 2 else { return .incomplete }
            length = UInt64(bytes[offset]) << 8 | UInt64(bytes[offset + 1])
            offset += 2
        } else if length == 127 {
            guard bytes.count >= offset + 8 else { return .incomplete }
            var value: UInt64 = 0
            for i in 0..<8 { value = value << 8 | UInt64(bytes[offset + i]) }
            length = value
            offset += 8
        }
        guard length <= UInt64(max(0, maxPayload)) else { return .violation }
        let count = Int(length)
        var mask: [UInt8] = []
        if masked {
            guard bytes.count >= offset + 4 else { return .incomplete }
            mask = Array(bytes[offset..<offset + 4])
            offset += 4
        }
        guard bytes.count >= offset + count else { return .incomplete }
        var payload = Array(bytes[offset..<offset + count])
        if masked {
            for i in 0..<count { payload[i] ^= mask[i & 3] }
        }
        return .frame(opcode: opcode, payload: payload, next: offset + count)
    }
}
