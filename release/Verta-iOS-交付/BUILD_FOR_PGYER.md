# 交给同事打包（Ad Hoc + 蒲公英 / TestFlight）

## 结论

可以。但注意：**模拟器验证过 ≠ 能直接装到 iPhone**，真机包必须用**付费开发者账号**签名分发。

两条路：

| | Ad Hoc + 蒲公英 | TestFlight |
|---|---|---|
| 需要你的 UDID | ✅ 要登记 | ❌ 不用 |
| 有效期 | 描述文件 1 年 | 每个构建 90 天 |
| 审核 | 无 | 内部测试无审核 |
| 上手 | 传 IPA 就能装 | 要配 App Store Connect |

公司有开发者账号的话，**TestFlight 更省事**；蒲公英在国内分发更方便，但要先把你的 iPhone UDID 加进 Ad Hoc 描述文件。

## 发给同事什么

整个 `ios/` 目录：

```
ios/
  VertaGlasses.xcodeproj/      # 已生成，可直接打开
  VertaGlasses/                # Swift 源码 + Info.plist
  make_project.rb              # 需要时重新生成工程（xcodeproj gem）
  README.md                    # 构建/运行说明
```

**不要发 `tools/.env`**（里面有你的 OpenRouter key）。App 的 key 在界面「翻译」里填，不写进代码。

## 同事的操作（Xcode）

1. 打开 `ios/VertaGlasses.xcodeproj`；
2. **Signing & Capabilities**：
   - Team 选公司团队；
   - Bundle Identifier 改成自己的（如 `com.<公司>.verta`，需在开发者后台注册）；
   - Capabilities 确认：**Background Modes → Audio**；
   - 如果 Archive 时报语音识别相关错误，再到开发者后台给 App ID 勾上 **Speech Recognition**；
3. 顶部选 **Any iOS Device (arm64)** → **Product → Archive**；
4. Organizer → **Distribute App → Ad Hoc** → 选团队 → Export 得到 `.ipa`；
   - 前提：**你的 iPhone UDID 已在 Ad Hoc 描述文件里**（Xcode → Window → Devices and Simulators 添加）；
5. 把 `.ipa` 传到蒲公英 → 生成安装页 → 把链接发你（蒲公英也支持直接传 TestFlight 构建）。

## 你这边

1. 提供 iPhone 的 UDID（蒲公英有「获取 UDID」页面，或连 Mac 用 Finder 查看）；
2. 装好后首次打开，允许：**麦克风、语音识别、本地网络**（缺一不可）；
3. iPhone 开**个人热点**（打开「最大兼容性」）；
4. 眼镜连这个热点（配网页填 Wi-Fi + 服务器地址）；
5. App 顶部会显示 `ws://172.20.10.1:8765/v1`（热点下），填进眼镜的服务器地址；
6. 点「开始识别」说话，或输入框打字测试。

要求：iPhone 系统 **iOS 17+**。

## 已知坑

| 现象 | 原因/处理 |
|---|---|
| 安装时提示「无法安装」 | UDID 没进 Ad Hoc 描述文件 |
| 打开后连不上眼镜 | 没允许「本地网络」；或 App 显示的不是热点 IP（界面会列出全部地址） |
| 语音没反应 | 模拟器不支持（真机才行）；或语音识别权限没给 |
| 切后台后断连 | iOS 会挂起 App；前台使用，或靠后台音频模式续命（审核要解释） |
| App 图标是白的 | 还没做图标，不影响测试 |
| 免费开发者账号 | 不能 Ad Hoc/蒲公英，只能 Xcode 直装，7 天过期 |

## 一句话版本

> 源码在 `ios/`，用你们团队的 Team + 自己的 Bundle ID，Archive 出 Ad Hoc IPA，把我的 UDID 加进描述文件，传蒲公英发我链接。App 里不存任何密钥，测试时我自己填。
