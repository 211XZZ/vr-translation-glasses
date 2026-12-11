# 手机 App：手机麦克风 → 眼镜

> **已选定方案（2026-12）**：手机在前台服务里跑 **WebSocket 服务端**（`ws://<手机IP>:8765/v1`），
> 眼镜直连手机热点。iOS 原型已实现并用模拟器 + 真眼镜验证（见 [ios/README.md](../ios/README.md)）。
> UDP 直推保留为备选（iOS 不适合、或不想开热点时用）。

目标：**不依赖电脑**，手机自己完成「收音 → 识别 → 翻译」，把译文用 NDJSON 直接推给眼镜显示。

```
手机麦 16 kHz ──► VAD 分段 ──► STT ──► 翻译 ──► NDJSON (UDP 4210) ──► 眼镜 ──► OLED
                                    ▲
                        发现：广播 hello → hello_ack / hello
```

---

## 1. 为什么是 UDP，而不是让手机当 WebSocket 服务端

- 眼镜是 **WebSocket 客户端**（连 `ws://<host>:8765/v1`），它不会主动连手机；
- iOS 不允许 App 在后台长期监听端口，手机热点下 IP 还会变；
- 固件已经支持 **UDP 4210** 直收 NDJSON，且收到 `hello` 会立刻回 `hello_ack` + `hello`——本身就是一套零配置发现 + 直推通道。

所以手机 App 的角色是「UDP 客户端」，不是「服务器」。电脑端的 `translate_server.py` 可以完全不在场。

> 混合模式（可选）：手机只做麦克风，把音频流给电脑，电脑做 STT+翻译再推眼镜。
> 这需要服务端支持音频上行（协议已预留 VTG1 帧，但服务端目前丢弃二进制帧），工作量在服务端，不在 App。

---

## 2. 协议（NDJSON v1 over UDP，详见 [protocol.md](protocol.md)）

| 用途 | 手机 → 眼镜 | 眼镜 → 手机 |
|---|---|---|
| 发现 | `{"v":1,"t":"hello","id":"app-xxx"}` | `{"v":1,"t":"hello_ack","seq":0}` + `{"v":1,"t":"hello","id":"98C377AD5AC8","fw":"0.1.0","model":"Verta HUD"}` |
| 字幕 | `{"v":1,"t":"sub","id":7,"k":"partial","txt":"火车"}` | — |
| 定稿 | `{"v":1,"t":"sub","id":7,"k":"final","txt":"火车站在哪里？","src":"Where is the train station?","ttl":8000}` | — |
| 清屏 | `{"v":1,"t":"clear"}` | — |
| 状态 | — | `{"v":1,"t":"status","battery":-1,"rssi":-64,...}`（每 10 s） |
| 心跳 | — | `{"v":1,"t":"ping"}`（每 10 s） |
| 位图（可选） | `{"v":1,"t":"fb",...}` 1bpp + RLE + base64 | — |

约束（固件实现决定）：

- 单条消息 ≤ **8192 B**；UDP 单包建议 ≤ **1400 B**（固件接收缓冲 1500）；
- 眼镜只把状态/心跳回给**最后一个发送者**，窗口 30 s——App 每 ~10 s 发一条消息即可保活；
- `sub.id` 相同的 partial 会覆盖同一行；`final` 到期（`ttl`）自动消失；
- 屏幕 128×64，3 行 × 16 px；ASCII 8×16 + GB2312 一级汉字 16×16。**中文生僻字会显示方框**，需要任意字体时走 `fb` 位图。

---

## 3. 发现与配对（已在真机验证）

```
广播 255.255.255.255:4210  {"t":"hello"}  →  眼镜回 hello_ack + hello
```

实测（Mac 上模拟手机）：单播、子网广播 `192.168.88.255`、全局广播 `255.255.255.255` 都能收到回执，含 `id / fw / model`。

**已知限制**：眼镜连着 WebSocket 服务端时，`TransportMux` 优先走 WS，回执会发给电脑而不是手机。

| 场景 | 发现 | 发字幕 |
|---|---|---|
| 纯手机（没有电脑服务端） | ✅ | ✅ |
| 电脑服务端同时在线 | ❌（回执走 WS） | ✅（只发不收） |

对策：

1. App 里做「收不到回执 → 手动输入 IP」的回退（眼镜状态页第一行就是 IP）；
2. 记住上次设备 IP，下次直接试；
3. 固件改进（见 §11）：让回执走**收到消息的那条传输**，或加 mDNS。

---

## 4. 手机端 STT / 翻译

### Android（建议先做，侧载方便）

| 环节 | 方案 | 说明 |
|---|---|---|
| STT | `SpeechRecognizer`（API 31+ 可 `createOnDeviceSpeechRecognizer`） | 免费、流式 partial；离线需下载语言包 |
| 翻译 | ML Kit Translation | 离线、免费、50+ 语言 |
| 保活 | 前台服务 + 常驻通知 | 熄屏后继续收音 |

### iOS

| 环节 | 方案 | 说明 |
|---|---|---|
| STT | `SFSpeechRecognizer`（`requiresOnDeviceRecognition = true`） | 免费、流式；需 `NSSpeechRecognitionUsageDescription` |
| 翻译 | Apple `Translation` framework（iOS 18+）或云端 API | Translation 需先下载语言包 |
| 保活 | `UIBackgroundModes = audio` + AVAudioSession | 系统可能仍限制长时间后台识别 |

### 云端兜底（两端通用）

OpenAI / Gemini / OpenRouter 的 chat 接口做翻译；key 存 Keychain / Keystore，绝不进仓库。
延迟比离线高 300–700 ms，但质量最好。识别也可以走云端（Whisper API 等）。

---

## 5. 延迟预算（端到端，目标 < 1.5 s）

| 环节 | 典型耗时 |
|---|---|
| VAD 静音收尾（可调 300–650 ms） | 0.3–0.65 s |
| STT partial / final | 0.2–0.5 s / 0.3–0.8 s |
| 翻译（离线 / 云端） | 0.1–0.3 s / 0.3–1.0 s |
| UDP 发送 + 渲染 | < 0.05 s |

---

## 6. 交互设计（MVP）

1. **首屏**：扫描（广播 hello）→ 设备列表（id / fw）→ 点选连接；扫不到时「手动输入 IP」。
2. **主界面**：大按钮「开始 / 停止」；顶部显示连接状态（status 回执的 rssi / battery）。
3. **说话**：partial 实时上屏；停顿后发 final（带 `ttl`）。
4. **语言**：目标语言下拉（英/中/日…）；「中↔英」一键切换。
5. **设置**：亮度（`cfg`）、字号、TTL、心跳间隔。

---

## 7. 权限与后台

Android：

```xml
<uses-permission android:name="android.permission.RECORD_AUDIO"/>
<uses-permission android:name="android.permission.INTERNET"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE"/>
<uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>
```

iOS（Info.plist）：

```xml
<key>NSMicrophoneUsageDescription</key><string>用于实时翻译字幕</string>
<key>NSSpeechRecognitionUsageDescription</key><string>用于把语音转成文字</string>
<key>UIBackgroundModes</key><array><string>audio</string></array>
```

---

## 8. 网络前提

- 手机与眼镜必须在**同一 2.4 GHz 局域网**；最稳的是**手机开热点、眼镜连热点**（不需要路由器）。
- iPhone 热点要打开「最大兼容性」（2.4 GHz），否则 ESP32-S3 连不上 5 GHz-only 热点。
- 眼镜 IP 可能变：优先用广播发现，其次记住 + 校验（收到 `hello_ack` 才算成功）。

---

## 9. 安全

- UDP 无认证、无加密，只适合可信局域网；公共 Wi-Fi 不要用。
- 云端 API key 只存系统安全存储（Keychain / Keystore），不写进代码或仓库。
- 需要更强隔离时可给协议加 token（v2）：`hello` 带 token，固件校验后再接受 `sub`。

---

## 10. 分阶段计划

| 阶段 | 内容 | 预估 |
|---|---|---|
| **P0（已完成）** | 协议验证工具 `tools/phone_sim.py`（UDP）+ `tools/phone_server_sim.py`（WS 服务端） | — |
| **P1（已完成原型）** | iOS：`NWListener` WS 服务端 + `SFSpeechRecognizer` + OpenRouter 翻译 + 深链接 | 已跑通 |
| P2 | Android MVP：前台服务 + WS 服务端 + `SpeechRecognizer` + ML Kit 翻译 | 4–6 天 |
| P2b | iOS 收尾：真机 STT、后台音频保活、热点 IP 显示、离线翻译 | 2–3 天 |
| P3 | 打磨：双向翻译、历史记录、离线语言包、错误提示、耗电优化 | 约 1 周 |
| P4 | 固件增强（可选）：回执走原传输、mDNS 发现、状态页二维码、`fb` 富文本 | 2–3 天 |

**MVP 验收标准**：手机不连电脑，开热点 → 眼镜连上 → App 说一句中文 → 眼镜 1.5 s 内显示英文。

---

## 11. 风险与对策

| 风险 | 对策 |
|---|---|
| iOS 后台识别被系统中断 | 前台使用为主；`audio` 后台模式 + 定时重启识别任务 |
| 连续识别发热/耗电（约 5–10 %/h） | 静音自动暂停、屏幕常亮可关 |
| 热点下眼镜 IP 变化 | 广播发现优先；失败回退手动 IP + 记住 |
| 中文生僻字显示方框 | 走 `fb` 位图（手机渲染任意字体/emoji） |
| App 分发 | Android 直接侧载 APK；iOS 用免费开发者账号（7 天）或 TestFlight |
| 眼镜同时连电脑服务端时发现失败 | App 提示「电脑服务端在线，已改为直推」；或先在眼镜设置页断开 WS |

---

## 12. 验证工具（现在就能跑）

```bash
# 1) 发现（要求眼镜没连电脑服务端）
python3 tools/phone_sim.py discover

# 2) 发一条定稿字幕
python3 tools/phone_sim.py send --host 192.168.88.205 \
    --text "火车站在哪里？" --src "Where is the train station?"

# 3) 模拟 partial 逐步变 final（看屏幕逐字出现）
python3 tools/phone_sim.py demo --host 192.168.88.205

# 4) 看眼镜的状态/心跳回执
python3 tools/phone_sim.py listen --host 192.168.88.205
```

这个脚本就是 App 网络层的参考实现（约 150 行），移植到 Kotlin/Swift 时一一对应即可。

---

## 13. 最小可行版本 checklist

- [ ] 广播发现 + 手动 IP 回退
- [ ] UDP 发送 partial / final（`sub`）
- [ ] 手机本地 STT（中文）
- [ ] 翻译到英文（离线或云端）
- [ ] 前台服务 / 后台音频保活
- [ ] 目标语言切换
- [ ] 连接状态与错误提示（收不到回执 ≠ 发不出去）
