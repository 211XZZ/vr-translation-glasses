# iOS 手机端（iPhone 当 WebSocket 服务端）

眼镜只认 `ws://<ip>:8765/v1`，谁跑服务端都行。这个 App 让 **iPhone 自己跑服务端**，
配合手机热点，出门只带手机 + 眼镜即可（不需要电脑）。

```
iPhone 麦 ──► SFSpeechRecognizer ──► 翻译 ──► NDJSON ──► NWListener(8765) ──► 眼镜
                     ▲                                        ▲
              眼镜连到 ws://<手机IP>:8765/v1 ◄───────────────┘
```

## 已验证

- iOS 16.4 模拟器（iPhone 16 Pro）里 `NWListener` 监听 8765，**真眼镜连上并显示字幕**；
- 握手 / 心跳：`hello → hello_ack`、`ping → pong`；
- 深链接发字幕：`verta://say?text=...`。

## 构建与运行

```bash
# 1. 生成工程（需要 xcodeproj gem；已装在 .work/gems）
GEM_HOME="$PWD/.work/gems" ruby ios/make_project.rb

# 2. 编译（DerivedData 指到工作区，避免写 ~/Library）
xcodebuild -project ios/VertaGlasses.xcodeproj -scheme VertaGlasses \
  -configuration Debug -sdk iphonesimulator \
  -destination 'platform=iOS Simulator,name=iPhone 16 Pro' \
  -derivedDataPath "$PWD/.work/DerivedData" \
  ARCHS=arm64 ONLY_ACTIVE_ARCH=NO \
  CONFIGURATION_BUILD_DIR="$PWD/.work/ios_build" build

# 3. 装进模拟器并启动
xcrun simctl install booted .work/ios_build/VertaGlasses.app
xcrun simctl launch booted com.verta.glasses
```

真机：Xcode 打开 `ios/VertaGlasses.xcodeproj`，选自己的 Team，直接 Run。
免费开发者账号 7 天有效期。

## 免费账号直接装手机（不用 IPA）

```bash
# 1. iPhone 用 USB 连 Mac，信任电脑；设置 → 隐私与安全性 → 开发者模式 打开
# 2. Xcode → Settings → Accounts → 加你的 Apple ID（免费）
# 3. 打开工程 → Signing & Capabilities → Team 选 Personal Team，Bundle ID 改唯一值
# 4. 顶部选你的 iPhone → ⌘R
# 5. 首次启动提示不受信任：设置 → 通用 → VPN与设备管理 → 信任
```

有效期 **7 天**，到期插上 Mac 重新 Run 一次即可。个人账号**不需要**导出 IPA，
也不能走蒲公英 OTA（开发签名只对已注册设备有效）。

命令行等价操作：

```bash
xcodebuild -project ios/VertaGlasses.xcodeproj -scheme VertaGlasses \
  -configuration Debug -destination 'platform=iOS,id=<UDID>' \
  -derivedDataPath .work/DerivedData -allowProvisioningUpdates build
xcrun devicectl device install app --device <UDID> \
  .work/DerivedData/Build/Products/Debug-iphoneos/VertaGlasses.app
```

## 使用

1. iPhone 开**个人热点**（设置 → 个人热点，打开「最大兼容性」）；
2. 眼镜连这个热点（配网页填 Wi-Fi 和服务器地址）；
3. App 顶部显示 `ws://<手机IP>:8765/v1`，把这个地址填进眼镜的服务器地址；
4. 点「开始识别」说话，或直接在输入框打字回车。

> 热点下手机 IP 通常是 `172.20.10.1`；模拟器里显示的是 Mac 的局域网 IP。

## 代码结构

| 文件 | 作用 |
|---|---|
| `PhoneServer.swift` | `NWListener` + 精简 RFC 6455 握手/帧解析，NDJSON 广播 |
| `SpeechEngine.swift` | `SFSpeechRecognizer` 流式识别，partial/final |
| `Translator.swift` | OpenRouter 翻译；没填 key 时原样透传 |
| `LocalAddress.swift` | 列出本机 IPv4（热点/局域网） |
| `AppModel.swift` | 状态机：握手、心跳、字幕发布、深链接 |
| `ContentView.swift` | 界面：连接状态、识别开关、手动发送、key 设置 |

## iOS 的限制（必须知道）

- **后台不能长期监听端口**：App 在前台时服务端可用；切后台靠 `UIBackgroundModes=audio`
  录音续命（Apple 审核可能关注，自用没问题）；
- **模拟器没有可用麦克风**（`SFSpeechRecognizer` 常报 1101），用输入框打字测试；
  真机识别正常；
- 免费开发者账号每 7 天要重装一次。

## 测试深链接

```bash
xcrun simctl openurl booted "verta://say?text=%E7%81%AB%E8%BD%A6%E7%AB%99%E5%9C%A8%E5%93%AA%E9%87%8C"
```
