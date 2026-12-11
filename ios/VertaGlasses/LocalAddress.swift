import Foundation

enum LocalAddress {

    /// All non-loopback IPv4 addresses, hotspots included.  On the simulator
    /// these are the Mac's addresses; on a real iPhone the Personal Hotspot
    /// shows up as 172.20.10.1.
    /// The address the glasses should use: prefer the LAN (192.168.x), then
    /// 10.x, and never the link-local 169.254.x.
    static func best() -> String? {
        let all = ipv4()
        return all.first { $0.hasPrefix("192.168.") }
            ?? all.first { $0.hasPrefix("10.") }
            ?? all.first { !$0.hasPrefix("169.254.") }
    }

    static func ipv4() -> [String] {
        var result: [String] = []
        var pointer: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&pointer) == 0, let first = pointer else { return result }
        defer { freeifaddrs(pointer) }

        var cursor: UnsafeMutablePointer<ifaddrs>? = first
        while let entry = cursor {
            let flags = entry.pointee.ifa_flags
            let up = (flags & 0x1) != 0        // IFF_UP
            let loopback = (flags & 0x8) != 0  // IFF_LOOPBACK
            if up && !loopback, let addr = entry.pointee.ifa_addr,
               addr.pointee.sa_family == UInt8(AF_INET) {
                var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
                if getnameinfo(addr, socklen_t(addr.pointee.sa_len),
                               &host, socklen_t(host.count), nil, 0,
                               NI_NUMERICHOST) == 0 {
                    let ip = String(cString: host)
                    if !ip.isEmpty, !result.contains(ip) {
                        result.append(ip)
                    }
                }
            }
            cursor = entry.pointee.ifa_next
        }
        return result
    }
}
