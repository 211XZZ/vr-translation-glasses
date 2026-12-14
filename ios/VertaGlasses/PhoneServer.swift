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
        var headerScanFrom = 0
        var upgraded = false
        var inFlight = 0
    }

    static let maxHeaderBytes = 8 * 1024
    static let maxPayloadBytes = 64 * 1024
    static let maxInFlight = 8

    private let queue = DispatchQueue(label: "verta.phone.server")
    private var listener: NWListener?
    private var wantListening = false
    private var clients: [UUID: Client] = [:]
    // Periodic UDP broadcast that tells glasses on this network where the
    // server lives ({"t":"advert","uri":"ws://<ip>:8765/v1"}).  The glasses
    // retarget their WebSocket client when they receive it, so moving between
    // home and office Wi-Fi (or a hotspot) needs no re-provisioning.
    private var advertTimer: DispatchSourceTimer?
    private var advertConnection: NWConnection?
    private var advertURI: String = ""

    var onClients: ((Int) -> Void)?
    /// Fired once a connection has completed the WebSocket handshake.
    var onUpgraded: ((UUID) -> Void)?
    var onLog: ((String) -> Void)?
    var onText: ((String) -> Void)?
    /// Fired whenever the advertised URI changes (network switch).
    var onAdvertURI: ((String) -> Void)?

    private(set) var port: UInt16 = 8765

    private func startAdverts() {
        stopAdverts()
        let connection = NWConnection(host: "255.255.255.255", port: 4210, using: .udp)
        connection.start(queue: queue)
        advertConnection = connection
        let timer = DispatchSource.makeTimerSource(queue: queue)
        timer.schedule(deadline: .now(), repeating: 5.0)
        timer.setEventHandler { [weak self] in self?.sendAdvert() }
        timer.resume()
        advertTimer = timer
    }

    private func stopAdverts() {
        advertTimer?.cancel()
        advertTimer = nil
        advertConnection?.cancel()
        advertConnection = nil
    }

    private func sendAdvert() {
        guard let ip = LocalAddress.best() else { return }
        let uri = "ws://\(ip):\(port)/v1"
        if uri != advertURI {
            advertURI = uri
            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.onAdvertURI?(uri)
            }
        }
        let json = "{\"v\":1,\"t\":\"advert\",\"uri\":\"\(uri)\"}"
        advertConnection?.send(content: Data(json.utf8),
                               completion: .contentProcessed { _ in })
        if clients.isEmpty { sweepAdvert(json, ip: ip) }
    }

    // iOS drops 255.255.255.255 sends without the multicast entitlement, so
    // also unicast the advert to every host of the /24 until a glasses connects.
    private func sweepAdvert(_ json: String, ip: String) {
        let parts = ip.split(separator: ".")
        guard parts.count == 4 else { return }
        let prefix = parts.prefix(3).joined(separator: ".")
        let fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard fd >= 0 else { return }
        defer { close(fd) }
        let bytes = Array(json.utf8)
        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = in_port_t(4210).bigEndian
        for host in 1...254 {
            let target = "\(prefix).\(host)"
            if target == ip { continue }
            inet_pton(AF_INET, target, &addr.sin_addr)
            _ = withUnsafePointer(to: &addr) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                    sendto(fd, bytes, bytes.count, 0, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
        }
    }

    func start(port: UInt16 = 8765) {
        stop()
        self.port = port
        wantListening = true
        startListener()
        startAdverts()
    }

    func stop() {
        wantListening = false
        stopAdverts()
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

    /// Call when the app returns to the foreground: iOS may have killed the
    /// listening socket and the broadcast socket while suspended.
    func ensureListening() {
        guard wantListening else { return }
        switch listener?.state {
        case .none, .some(.failed), .some(.cancelled):
            startListener()
        default:
            break
        }
        startAdverts()
    }

    private func startListener() {
        listener?.cancel()
        listener = nil
        let port = self.port
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        guard let nwPort = NWEndpoint.Port(rawValue: port),
              let listener = try? NWListener(using: params, on: nwPort) else {
            onLog?("cannot listen on :\(port)")
            scheduleListenerRestart()
            return
        }
        listener.newConnectionHandler = { [weak self] conn in
            self?.accept(conn)
        }
        listener.stateUpdateHandler = { [weak self, weak listener] state in
            switch state {
            case .ready:
                self?.onLog?("listening on :\(port)")
            case .failed(let error):
                self?.onLog?("listener failed: \(error)")
                DispatchQueue.main.async { self?.listenerFailed(listener) }
            default:
                break
            }
        }
        listener.start(queue: queue)
        self.listener = listener
    }

    private func listenerFailed(_ failed: NWListener?) {
        guard wantListening, let failed, failed === listener else { return }
        failed.cancel()
        listener = nil
        scheduleListenerRestart()
    }

    private func scheduleListenerRestart() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
            guard let self, self.wantListening, self.listener == nil else { return }
            self.startListener()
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
            guard let headerEnd = WebSocketFrameParser.headerEnd(in: client.buffer,
                                                                 from: client.headerScanFrom) else {
                if client.buffer.count > Self.maxHeaderBytes {
                    drop(id)
                    return
                }
                clients[id]?.buffer = client.buffer
                clients[id]?.headerScanFrom = max(0, client.buffer.count - 3)
                return
            }
            guard headerEnd <= Self.maxHeaderBytes else {
                drop(id)
                return
            }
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
            onUpgraded?(id)
        }

        var offset = 0
        parsing: while true {
            switch WebSocketFrameParser.parse(client.buffer, at: offset,
                                              maxPayload: Self.maxPayloadBytes) {
            case .incomplete:
                break parsing
            case .violation:
                drop(id)
                return
            case let .frame(opcode, payload, next):
                offset = next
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
        }
        if offset > 0 { client.buffer.removeFirst(offset) }
        // Write back only the read state: sendFrame may have updated inFlight,
        // and a dropped client must stay dropped.
        clients[id]?.buffer = client.buffer
    }

    private func sendFrame(_ opcode: UInt8, _ payload: [UInt8], to id: UUID,
                           droppable: Bool = false) {
        // Only upgraded connections can receive WebSocket frames.
        guard let client = clients[id], client.upgraded else { return }
        if droppable, client.inFlight >= Self.maxInFlight { return }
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
        clients[id]?.inFlight += 1
        client.conn.send(content: Data(frame), completion: .contentProcessed { [weak self] _ in
            self?.clients[id]?.inFlight -= 1
        })
    }

    // MARK: - send

    /// Broadcast to every upgraded client.  `droppable` messages are skipped
    /// for a client that is not keeping up.
    func send(_ text: String, droppable: Bool = false) {
        let payload = Array(text.utf8)
        queue.async { [weak self] in
            guard let self else { return }
            for id in Array(self.clients.keys) {
                self.sendFrame(0x1, payload, to: id, droppable: droppable)
            }
        }
    }

    func send(_ text: String, to id: UUID) {
        let payload = Array(text.utf8)
        queue.async { [weak self] in
            self?.sendFrame(0x1, payload, to: id)
        }
    }

    // MARK: - helpers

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
