# Verta — VR 翻译眼镜

一副把**双语字幕**投到你眼前的眼镜：别人说英文，它显示英文+中文释义；你说中文，它显示英文并读给你听。日常对话里练听力、口语和表达。

```
麦克风 ──► 语音识别 ──► 语种判定 ──► 离线翻译 ──► Wi-Fi ──► ESP32-S3 ──► OLED
                                    └──► 语料本 ──► 跟读评分
```

## 两种用法

| 方式 | 说明 | 状态 |
|---|---|---|
| **手机 App（推荐）** | iPhone 跑 WebSocket 服务端，眼镜直连；翻译全部离线 | ✅ 真机可用 |
| 电脑服务端 | Mac/树莓派跑 `tools/translate_server.py`，需蓝牙耳机麦克风 | ✅ 可用 |

## 实物

原型为单眼合光结构：旧眼镜框 + 30 mm 非球面透镜 + 12×9 cm 分光镜，OLED 经 45° 分光镜叠在视线前方；主机用 ESP32-S3，桌面上可见卡尺、镜片与正在装配的光路件。

<table>
<tr>
<td width="52%" valign="top"><img src="docs/images/desk-setup.jpg" alt="Verta 原型工作台：眼镜框、透镜、分光镜与卡尺"></td>
<td width="48%" valign="top"><img src="docs/images/app-ios.jpg" alt="Verta iOS App：连接状态、跟读练习与最近一句双向字幕"></td>
</tr>
<tr>
<td align="center"><sub>原型与装配现场（眼镜框 / 透镜 / 分光镜 / 卡尺）</sub></td>
<td align="center"><sub>iPhone 端 Verta：眼镜已连接，最近一句中英对照</sub></td>
</tr>
</table>

## 目录

```
README.md
docs/                     设计与协议文档
  functional-spec.md        功能说明书
  product-design.md         产品设计 + 测试命令 + 踩坑记录
  protocol.md               NDJSON v1 协议
  hardware.md               物料、接线、光学
  translation-server.md     电脑端服务端部署
  ota.md                    OTA 与回滚
  icon-1024.png             应用图标预览
  images/                   实物照片与 App 截图（README 展示用）
firmware/                 ESP32-S3 固件（ESP-IDF v5.4）
  components/               vtg_core / font / board / config / display / net / audio / power / app
  host/                     主机单元测试
  arduino_test/             点屏、I2C 扫描
ios/                      iPhone App（SwiftUI）
  VertaGlasses/             源码 + Assets（图标）
  VertaGlasses.xcodeproj    直接用 Xcode 打开
  tests/                    主机单元测试 + 端到端测试
  make_project.rb           重新生成工程
  make_icon.py              重新生成图标
  README.md / BUILD_FOR_PGYER.md
tools/                    电脑端工具
  translate_server.py       WebSocket 翻译服务端
  probe_pipeline.py         不开麦克风的链路验证
  phone_sim.py              手机→眼镜 UDP 直推参考实现
  phone_server_sim.py       手机当服务端参考实现
  gen_font.py               重新生成字体子集
  requirements*.txt
release/                  交付物（工程压缩包、说明书、图标）
```

## 快速开始（手机 App）

```bash
# 1. 用 Xcode 打开 ios/VertaGlasses.xcodeproj，选 Personal Team，⌘R 装到手机
# 2. 手机与眼镜连同一个 2.4 GHz Wi-Fi（或手机开热点，打开「最大兼容性」）
# 3. App 首屏显示 ws://<手机IP>:8765/v1，填进眼镜配网页
# 4. 点「开始」说话
```

首次使用需允许：麦克风、语音识别、本地网络。

## 快速开始（电脑服务端）

```bash
python3 -m pip install -r tools/requirements.txt
python3 tools/translate_server.py --provider demo      # 不用 key 验证链路
python3 tools/translate_server.py --provider openrouter --dst-lang en --device 1
```

详见 [翻译服务端](docs/translation-server.md)。

## 测试

```bash
# iOS 主机单元测试（68 项）
SDK=$(xcrun --sdk macosx --show-sdk-path)
swiftc -sdk "$SDK" -target arm64-apple-macosx14.0 \
  -module-cache-path /tmp/mc -O -o /tmp/logictests \
  ios/tests/main.swift ios/VertaGlasses/TextUtils.swift \
  ios/VertaGlasses/CorpusStore.swift ios/VertaGlasses/Pronunciation.swift \
  ios/VertaGlasses/PracticeDefaults.swift
/tmp/logictests

# 固件主机测试
cd firmware/host && ./run_tests.sh
```

## 固件

```bash
cd firmware
source ~/esp/esp-idf/export.sh
idf.py set-target esp32s3 && idf.py build
idf.py -p /dev/cu.usbmodemXXXX flash monitor
python3 ../tools/ota_push.py 192.168.88.205   # 或走 OTA
```

## 已知限制

- ESP32-S3 只有 BLE，**没有 Bluetooth Classic / LE Audio**，蓝牙耳机必须连手机，眼镜不能直推音频；
- 0.39" Micro OLED（HDMI 驱动板）无法直驱，需换 SPI/QSPI 屏；
- 眼镜显示区 3 行 × 16 格，长句自动分页；
- 字体含 GB2312 一级汉字，生僻字显示为方框；
- iOS 后台会挂起 App，服务端随之中断。

## 文档

- [功能说明书](docs/functional-spec.md)
- [产品设计](docs/product-design.md)
- [协议](docs/protocol.md)
- [硬件与光学](docs/hardware.md)
- [翻译服务端](docs/translation-server.md)
- [OTA 更新](docs/ota.md)
- [iOS 工程说明](ios/README.md)
