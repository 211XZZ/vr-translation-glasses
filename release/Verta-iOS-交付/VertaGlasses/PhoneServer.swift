import Foundation
import Network
import CryptoKit

/// Minimal WebSocket server for the glasses (NDJSON v1).
///
/// The glasses are plain `esp_websocket_client` clients: we only need the
/// RFC 6455 handshake plus text/ping/close frames.  Everything else (NDJSON)
/// is handled by the caller.
final class PhoneServer {

    struct Client {
        let id: UUID
        let conn: NWConnection
        var buffer: [UInt8] = []
        var upgraded = false
    }

    private let queue = DispatchQueue(label: "verta.phone.server")
    private var listener: NWListener?
    private var clients: [UUID: Client] = [:]

    var onClients: ((Int) -> Void)?
    /// Fired once a connection has completed the WebSocket handshake.
    var onUpgraded: ((Int) -> Void)?
    var onLog: ((String) -> Void)?
    var onText: ((String) -> Void)?

    private(set) var port: UInt16 = 8765

    func start(port: UInt16 = 8765) {
        stop()
        self.port = port
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        guard let nwPort = NWEndpoint.Port(rawValue: port),
              let listener = try? NWListener(using: params, on: nwPort) else {
            onLog?("cannot listen on :\(port)")
            return
        }
        listener.newConnectionHandler = { [weak self] conn in
            self?.accept(conn)
        }
        listener.stateUpdateHandler = { [weak self] state in
            switch state {
            case .ready:
                self?.onLog?("listening on :\(port)")
            case .failed(let error):
                self?.onLog?("listener failed: \(error)")
            default:
                break
            }
        }
        listener.start(queue: queue)
        self.listener = listener
    }

    func stop() {
        listener?.cancel()
        listener = nil
        queue.async { [weak self] in
            guard let self else { return }
            for (_, client) in self.clients {
                client.conn.cancel()
            }
            self.clients.removeAll()
            self.onClients?(0)
        }
    }

    // MARK: - connection

    private func accept(_ conn: NWConnection) {
        let id = UUID()
        clients[id] = Client(id: id, conn: conn)
        conn.stateUpdateHandler = { [weak self] state in
            switch state {
            case .failed, .cancelled:
                self?.drop(id)
            default:
                break
            }
        }
        conn.start(queue: queue)
        receive(id)
        // The handshake is not done yet: never send frames or report the
        // client as connected until it is upgraded, otherwise the HTTP
        // response is corrupted and the glasses cannot connect at all.
        onClients?(upgradedCount)
    }

    private func receive(_ id: UUID) {
        guard let client = clients[id] else { return }
        client.conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) {
            [weak self] data, _, isComplete, error in
            guard let self else { return }
            if let data, !data.isEmpty {
                self.consume(id, Array(data))
            }
            if isComplete || error != nil {
                self.drop(id)
            } else {
                self.receive(id)
            }
        }
    }

    private func drop(_ id: UUID) {
        guard let client = clients.removeValue(forKey: id) else { return }
        client.conn.cancel()
        onClients?(upgradedCount)
    }

    private var upgradedCount: Int {
        clients.values.filter { $0.upgraded }.count
    }

    private func consume(_ id: UUID, _ chunk: [UInt8]) {
        guard var client = clients[id] else { return }
        client.buffer.append(contentsOf: chunk)

        if !client.upgraded {
            guard let headerEnd = indexOfCRLFCRLF(client.buffer) else { return }
            let header = String(decoding: client.buffer[0..<headerEnd], as: UTF8.self)
            client.buffer.removeFirst(headerEnd + 4)
            guard let key = headerValue(header, "sec-websocket-key") else {
                drop(id)
                return
            }
            let accept = Self.acceptKey(key)
            let response = "HTTP/1.1 101 Switching Protocols\r\n"
                + "Upgrade: websocket\r\n"
                + "Connection: Upgrade\r\n"
                + "Sec-WebSocket-Accept: \(accept)\r\n\r\n"
            client.conn.send(content: Data(response.utf8), completion: .contentProcessed { _ in })
            client.upgraded = true
            clients[id] = client
            onLog?("client upgraded")
            onClients?(upgradedCount)
            onUpgraded?(upgradedCount)
        }

        parseFrames(id, &client)
        clients[id] = client
    }

    private func parseFrames(_ id: UUID, _ client: inout Client) {
        var buffer = client.buffer
        while buffer.count >= 2 {
            let b0 = buffer[0]
            let b1 = buffer[1]
            let opcode = b0 & 0x0F
            let masked = (b1 & 0x80) != 0
            var length = Int(b1 & 0x7F)
            var offset = 2
            if length == 126 {
                guard buffer.count >= 4 else { break }
                length = Int(buffer[2]) << 8 | Int(buffer[3])
                offset = 4
            } else if length == 127 {
                guard buffer.count >= 10 else { break }
                var value: UInt64 = 0
                for i in 0..<8 { value = value << 8 | UInt64(buffer[2 + i]) }
                length = Int(value)
                offset = 10
            }
            var mask: [UInt8] = []
            if masked {
                guard buffer.count >= offset + 4 else { break }
                mask = Array(buffer[offset..<offset + 4])
                offset += 4
            }
            guard buffer.count >= offset + length else { break }
            var payload = Array(buffer[offset..<offset + length])
            if masked {
                for i in 0..<length { payload[i] ^= mask[i % 4] }
            }
            buffer.removeFirst(offset + length)

            switch opcode {
            case 0x1:
                if let text = String(bytes: payload, encoding: .utf8) {
                    onText?(text)
                }
            case 0x8:
                sendFrame(0x8, [], to: id)
                drop(id)
                return
            case 0x9:
                sendFrame(0xA, payload, to: id)
            default:
                break
            }
        }
        client.buffer = buffer
    }

    private func sendFrame(_ opcode: UInt8, _ payload: [UInt8], to id: UUID) {
        // Only upgraded connections can receive WebSocket frames.
        guard let client = clients[id], client.upgraded else { return }
        var frame: [UInt8] = [0x80 | opcode]
        let count = payload.count
        if count < 126 {
            frame.append(UInt8(count))
        } else if count <= 0xFFFF {
            frame.append(126)
            frame.append(UInt8((count >> 8) & 0xFF))
            frame.append(UInt8(count & 0xFF))
        } else {
            frame.append(127)
            var value = UInt64(count)
            var bytes = [UInt8](repeating: 0, count: 8)
            for i in 0..<8 {
                bytes[7 - i] = UInt8(value & 0xFF)
                value >>= 8
            }
            frame.append(contentsOf: bytes)
        }
        frame.append(contentsOf: payload)
        client.conn.send(content: Data(frame), completion: .contentProcessed { _ in })
    }

    // MARK: - send

    func send(_ text: String) {
        let payload = Array(text.utf8)
        queue.async { [weak self] in
            guard let self else { return }
            for id in self.clients.keys {
                self.sendFrame(0x1, payload, to: id)
            }
        }
    }

    // MARK: - helpers

    private func indexOfCRLFCRLF(_ bytes: [UInt8]) -> Int? {
        guard bytes.count >= 4 else { return nil }
        for i in 0...(bytes.count - 4) {
            if bytes[i] == 13, bytes[i + 1] == 10, bytes[i + 2] == 13, bytes[i + 3] == 10 {
                return i
            }
        }
        return nil
    }

    private func headerValue(_ header: String, _ name: String) -> String? {
        for line in header.split(separator: "\r\n") {
            let parts = line.split(separator: ":", maxSplits: 1)
            if parts.count == 2,
               parts[0].trimmingCharacters(in: .whitespaces).lowercased() == name {
                return parts[1].trimmingCharacters(in: .whitespaces)
            }
        }
        return nil
    }

    private static func acceptKey(_ key: String) -> String {
        let magic = key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        let digest = Insecure.SHA1.hash(data: Data(magic.utf8))
        return Data(digest).base64EncodedString()
    }
}
