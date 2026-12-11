# 翻译服务端（云端 STT + 翻译）

这条链路负责“翻译”，眼镜只负责显示：

```
麦克风 ──► 语音识别 (STT) ──► 翻译 ──► NDJSON/WebSocket ──► ESP32-S3 眼镜
(电脑/树莓派)     云端 API          云端 API                    OLED 字幕
```

代码：`tools/translate_server.py`（单文件）。眼镜是 **WebSocket 客户端**，主动连到这台电脑，所以电脑和眼镜必须在同一个 Wi-Fi 下。

---

## 1. 先跑 demo（不用 key、不用麦克风）

```bash
cd "/Users/apple/Desktop/VR Translation Glasses"
python3 -m pip install -r tools/requirements.txt   # 已装过可跳过
python3 tools/translate_server.py --provider demo
```

启动后终端会打印：

```
glasses : ws://192.168.x.x:8765/v1
status  : http://192.168.x.x:8765/
```

- 浏览器打开 `status` 地址，能看到服务端状态和最近字幕。
- 眼镜连上后，每 3.5 秒会收到一条中英双语字幕（先 partial 后 final），用来验证整条显示链路。

**眼镜怎么连？** 第一次开机屏幕会显示配网热点：

```
AP Verta-XXXX   密码 vtg-<PIN>（见眼镜屏幕）
```

手机连上热点 → 打开 `http://192.168.4.1/` → Wi-Fi 名/密码填家里的网络 →
翻译服务器填 `ws://<电脑IP>:8765/v1` → 保存并重启。眼镜就会主动连这个地址。

> 电脑 IP 变了就要重新配一次。建议在路由器里给电脑做 DHCP 固定地址。

---

## 2. 配置云端 API

只需要 **一个** provider。Key 不要写进代码或提交到仓库：可以 `export` 到环境变量，
也可以写进 `tools/.env`（服务端启动时会自动加载，路径按脚本所在目录解析，从哪个目录启动都行；**真实环境变量优先**，所以临时覆盖很方便）。需要 Python 3.9+。云端请求超时 15 秒，遇到 429/5xx/超时自动重试一次：

```bash
cp tools/.env.example tools/.env && chmod 600 tools/.env
# 编辑 tools/.env，填 OPENROUTER_API_KEY=...
```

### 方案 A：OpenAI（识别 + 翻译，支持流式 partial）

```bash
export OPENAI_API_KEY=sk-...
python3 tools/translate_server.py --provider openai --dst-lang zh
```

- 识别：`/v1/audio/transcriptions`，默认模型 `gpt-4o-mini-transcribe`
- 翻译：`/v1/chat/completions`，默认模型 `gpt-4o-mini`，流式输出 → 屏幕上的字会逐步变长
- 换模型：`--stt-model`、`--chat-model`
- 兼容代理/中转：`export OPENAI_BASE_URL=https://你的地址/v1`

### 方案 B：Gemini（一次调用同时识别 + 翻译）

```bash
export GEMINI_API_KEY=...
python3 tools/translate_server.py --provider gemini --dst-lang zh
```

- 默认模型 `gemini-2.5-flash`，用 `--model` 覆盖
- 音频以 WAV 内联发送，返回 JSON：`{"src":...,"dst":...,"slang":...}`
- Gemini 路径没有逐字 partial，说完一句后直接出 final
- Key 也接受 `GOOGLE_API_KEY`

### 方案 C：OpenRouter 免费文本模型 + 本地 Whisper（完全免费，已实测）

OpenRouter 的免费模型是 `:free` 后缀，2026-12 时全站只有 13 个：

| 模型 | 输入 | 适合 | 实测（本机 2026-12-01） |
|---|---|---|---|
| `baidu/ernie-5.5-flash-preview:free` | 文本 | **英→中首选** | ✅ 1.7 s，译文自然 |
| `nvidia/nemotron-3.5-lightning:free` | 文本 | 速度优先/备选 | ✅ 5.5 s，正确 |
| `google/gemma-4-31b-it:free` | 文本 | 其它语向 | ⚠️ 免费池 429，需重试 |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | 文本/音频/图像/视频 | 唯一免费音频模型 | ⚠️ 音频要 $0.50 余额 |
| `openrouter/free` | 文本/图像 | ❌ 不要用 | 随机路由，延迟/质量不可控 |

**关键实测结论：零余额账号不能用任何音频接口。**

- `omni` 音频：`402 This request requires at least $0.50 in balance for audio`
- `/audio/transcriptions`：`402 Insufficient credits. This account never purchased credits`
- 纯文本 `chat/completions`：免费模型可以正常用（ERNIE 实测通过）

所以真正零成本的组合是：**本地 faster-whisper 识别 + OpenRouter 免费文本模型翻译**。

```bash
# 一次性安装本地识别（约 100 MB 依赖）
python3 -m pip install -r tools/requirements-local-stt.txt

# 国内网络下载模型走镜像
export HF_ENDPOINT=https://hf-mirror.com

export OPENROUTER_API_KEY=sk-or-v1-...
python3 tools/translate_server.py --provider openrouter --local-stt-model base
```

> `--provider openrouter` 现在会自动选本地 Whisper（`--stt-provider auto`），
> 不需要额外加 `--stt-provider local`。

实测：1.45 秒英文语音 → 本地识别 + ERNIE 翻译总计 **2.9 秒**，其中识别不上传、
不占 OpenRouter 音频额度，也不花钱。

| 本地模型 | 大小 | 建议 |
|---|---|---|
| `tiny` | ~75 MB | 最快，安静环境够用，口音重时容易错 |
| `base` | ~145 MB | 默认，安静室内/近距离 |
| `small` | ~480 MB | 更准，嘈杂环境/远场，CPU 慢一些 |
| `medium` / `large-v3` | 1.5–3 GB | 准确率最好，实时性差，不建议笔记本 CPU |

如果以后愿意充值：

```bash
# 充 ≥ $0.50：解锁音频，免费 omni 模型一次完成识别+翻译（仍受 50 次/天限制）
python3 tools/translate_server.py --provider openrouter --openrouter-mode omni

# 充过值：OpenRouter STT（Whisper，约 $0.0002/分钟）+ 免费文本模型
python3 tools/translate_server.py --provider openrouter --openrouter-mode text
```

> 免费额度（2026-12 官方规则）：`:free` 模型 **20 请求/分钟**，历史充值少于 $10 时
> **50 请求/天**；累计充值 ≥ $10 后提升到 **1000 请求/天**。
> 按“一句话一请求”算，50 次只够聊 5–15 分钟，适合验证，不适合日常长时间使用。
> 免费端点通常会用你的输入做改进/训练，敏感内容不要走免费模型。

### 语言

```bash
--dst-lang zh      # Simplified Chinese（默认）
--dst-lang en      # English
--dst-lang ja      # 日本語 ...
```

中文→英文（常用）：

```bash
python3 tools/translate_server.py --provider openrouter --src-lang zh --dst-lang en
```

> 建议固定源语言：Whisper 在**短句**上自动判定语种很容易出错（实测把一句中文听成韩语）。
> `--src-lang zh` 会跳过语言检测直接按中文解码；代价是英文也会被当中文，混说时再改回 `auto`。

`zh / zh-tw / en / ja / ko / es / fr / de / ru / ar / th / vi / id / pt / it` 会映射成完整语言名送给模型，其它值原样传递。

---

## 3. 麦克风

默认打开电脑的默认麦克风，16 kHz 单声道。先确认设备：

```bash
python3 tools/translate_server.py --list-audio
python3 tools/translate_server.py --provider openai --device 2
```

分段逻辑（免去云端流式音频的复杂度）：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--vad-threshold` | 500 | RMS 门限；环境吵就调高，说话轻就调低 |
| `--silence-ms` | 650 | 停顿多久算一句话结束 |
| `--min-speech-ms` | 350 | 太短的咳嗽/杂音直接丢掉 |
| `--max-utterance-ms` | 12000 | 一句话最长 12 秒，强制切段 |
| `--partials` / `--no-partials` | on | OpenAI 逐字上屏开关 |
| `--ttl` | 8000 | 字幕在屏幕上停留的毫秒数 |
| `--mic-timeout` | 5.0 | 麦克风这么多秒没数据（如 USB/蓝牙麦拔掉）就自动重开 |

一句话的延迟 ≈ 停顿判定（0.65 s）+ 识别（0.5–1.5 s）+ 翻译（0.3–1 s）。

---

## 4. 不接麦克风也能测：text 模式

### 先用一段 wav 验证 key / 模型（不走麦克风、不连眼镜）

```bash
python3 tools/probe_pipeline.py --provider openrouter --wav .work/test_en.wav
# source : Where is the train station?
# target : 火车站在哪里？
# took   : 2.77 s
```

`probe_pipeline.py` 复用服务端同一套 backend，只打印结果；失败会返回非 0，适合用来区分
“key/模型不对”和“麦克风没声音”。`--provider` 也支持 `openai` / `gemini`。

```bash
python3 tools/translate_server.py --provider text
```

在终端输入：

```
Hello, where is gate B12? || 你好，B12 登机口在哪里？
早上好                          # 只写译文也可以
                                # 空行 = 清屏
```

适合调字号、行数、TTL，不花 API 费用。

---

## 5. 眼镜端相关设置

- 协议：NDJSON v1，详见 [`docs/protocol.md`](protocol.md)
- 服务器发的一条最终字幕：

```json
{"v":1,"t":"sub","id":7,"k":"final","txt":"火车站在哪里？","src":"Where is the train station?","lang":"zh","ttl":8000}
```

- 眼镜每 10 秒上报 `status`（电量/RSSI/固件），服务端会打日志
- 双向心跳：眼镜发 `ping`，服务端回 `pong`；服务端不主动 ping
- **电脑 IP 变了不用重新配网**：短按按键，OLED 状态页上有 `IP x.x.x.x`；浏览器打开
  `http://x.x.x.x/`，改 “Translation server” 那一栏保存即可，Wi-Fi 两栏留空表示不改。
  （这条走的是 STA 模式下 80 端口的设置页，见 [`docs/ota.md`](ota.md)。）
- 想同时显示原文：给眼镜发配置 `{"v":1,"t":"cfg","show_src":true}`，或在 `menuconfig` 里打开 `VTG_SHOW_SOURCE`
- 鉴权（可选）：`--token abc123`，眼镜的 URI 要写成 `ws://IP:8765/v1?token=abc123`（访问日志只记路径，不会打印 token）

---

## 6. 安全与网络

- 默认监听 `0.0.0.0:8765`，只在可信局域网里用；不要直接映射到公网
- 需要跨公网时，用反向代理加 TLS（`wss://`）+ token，或走 ZeroTier/Tailscale 之类的内网
- 路由器如果开了 **AP 隔离 / 客户端隔离**，眼镜连不上电脑；关掉它
- macOS 第一次运行会弹“是否允许 Python 接受传入连接”，选允许
- iPhone 个人热点通常允许设备互访，但部分运营商热点会隔离，连不上就换普通路由器

---

## 7. 故障排查

| 现象 | 检查 |
|---|---|
| 眼镜一直显示 `Link none` | 服务器地址是否是电脑当前 IP；电脑防火墙；AP 隔离 |
| 重启服务端后眼镜没反应 | 会自动重连，约 3–6 秒（`enable_close_reconnect` 已打开，正常 close 也会重连）；超过 10 秒看眼镜状态页的 `Link` |
| `http://IP:8765/` 打不开 | 服务没启动 / 端口被占 / 不在同一网段 |
| 有字幕但英文原文不显示 | `show_src` 没开（这是预期默认） |
| 字幕重复或抖动 | 环境噪音触发 VAD，调高 `--vad-threshold` |
| 每句都被切成两半 | `--silence-ms` 调大，比如 900 |
| OpenAI 401 | key 没 export 到同一个 shell，或用了中转地址没配 `OPENAI_BASE_URL` |
| Gemini 400 | 模型名不对，或该 key 没开通对应模型 |
| OpenRouter 429 | 免费额度用完（20/min 或 50/day），或免费池被上游限流；等一会重试 |
| OpenRouter 402 | 用了音频接口但余额不足；改 `--stt-provider local`，或充值 ≥ $0.50 |
| 本地模型下载失败 | `export HF_ENDPOINT=https://hf-mirror.com` 后重试 |
| 本地识别太慢 | 换 `--local-stt-model tiny`；Apple Silicon 可试 `--local-stt-device mps` |
| OpenRouter 404 | 模型 id 写错，或该 `:free` 模型已下架（以模型页为准） |
| omni 模式很慢 | 推理模型在“思考”，把 `--reasoning-effort` 设为 `none`，或改用 `text` 模式 |
| 没有麦克风权限 | 系统设置 → 隐私与安全性 → 麦克风 → 允许终端/Python |
| 中文变成方框 | 字体子集没有该字（GB2312 一级 + ASCII），换常用字或重新生成字体 |

---

## 8. 为什么不用手机直接跑？

“手机麦克风 → 手机识别翻译 → 眼镜”需要写一个 iOS/Android App（或 HTTPS 网页），这是下一步工作。当前这个服务端把 **识别和翻译放在电脑/树莓派** 上，是拿到可用效果最快的路径；以后手机 App 只要把同样的 NDJSON 发到眼镜即可，协议不用改。
