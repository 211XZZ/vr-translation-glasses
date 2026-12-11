# Verta v1 显示协议

一帧一条 JSON（NDJSON）。WebSocket 用 **text frame**，UDP 用一个 datagram 一条消息。
UDP 上不以 `{` 开头的数据包会被当成一条纯文本字幕（兼容 SmartGlasses_LiveTranslation 的发送方式）。

- 编码：UTF-8，JSON 可以带换行，接收端会去掉尾部空白
- 单条上限：8192 字节；字幕文本上限 4096 字节
- 版本字段 `v` 目前固定为 `1`，接收端不强制校验
- 所有字段名都有完整写法；`t` 的类型值区分大小写

---

## 消息类型

| `t` | 方向 | 作用 |
|---|---|---|
| `sub` | 服务端 → 眼镜 | 字幕（partial / final） |
| `clear` | 服务端 → 眼镜 | 清空字幕 |
| `cfg` | 服务端 → 眼镜 | 亮度、行数、宽度、TTL 等，写入 NVS |
| `fb` | 服务端 → 眼镜 | 1bpp 位图块，直接刷屏 |
| `hello` | 眼镜 → 服务端 | 上线上报设备 ID / 固件 / 型号 |
| `hello_ack` | 服务端 → 眼镜 | 确认上线 |
| `status` | 眼镜 → 服务端 | 每 10 秒上报电量 / RSSI / 固件 |
| `ping` / `pong` | 双向 | 心跳，原样带回 `ts` |
| `ack` | 双向 | 可选确认，`seq` 原样返回 |
| `err` | 双向 | 错误文本，`error` 字段 |

眼镜不动时也会发 `hello`；断线重连后由 `esp_websocket_client` 自动重连，重连成功会再发一次。

---

## `sub` 字幕

```json
{"v":1,"t":"sub","id":7,"k":"partial","txt":"火车","ttl":3000}
{"v":1,"t":"sub","id":7,"k":"final","txt":"火车站在哪里？","src":"Where is the train station?","lang":"zh","slang":"en","ttl":8000}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 建议 | 同一条字幕的 partial/final 用同一个 id；partial 按 id 就地替换 |
| `k` | 否 | `partial` / `interim` = 未完成；其它值或省略 = final |
| `final` | 否 | 布尔，`k` 不存在时使用 |
| `txt` | 是* | 译文；`*` `txt` 和 `src` 至少有一个非空 |
| `src` | 否 | 原文，只有 `show_src` 打开时才显示 |
| `lang` / `slang` | 否 | 译文/原文语言代码，仅作元数据，不上屏 |
| `ttl` | 否 | final 在屏幕上的存活毫秒数，缺省用设备配置（默认 8000） |

渲染规则：

- 默认最多 3 行，**底部对齐**，新句子从下面出现，旧句子向上滚并到期消失
- 同一 `id` 的 partial 不会新开一行，而是替换该条字幕
- partial 不参与 TTL 计时；final 才开始计时
- 换行由眼镜自己按字宽计算（ASCII 1 格，CJK 2 格），不需要发送方折行
- 单行放不下时在词/字边界折行；超长行末尾显示省略号

`clear` 立即清空所有字幕和位图。

---

## `cfg` 配置

```json
{"v":1,"t":"cfg","brightness":180,"lines":3,"cells":16,"show_src":true,"ttl":10000}
```

| 字段 | 范围 | 说明 |
|---|---|---|
| `brightness` | 0–255 | SSD1306 对比度；UART 桥接屏为背光 |
| `lines` | 1–6 | 字幕行数（还会受屏幕高度限制） |
| `cells` | 4–64 | 每行宽度（ASCII 格数），用于强制折行 |
| `show_src` | bool | 是否在译文上方显示原文 |
| `ttl` | 500–120000 | final 默认存活毫秒数 |

所有字段可只发一部分；生效后写入 NVS，重启保留。越界值整条消息被拒绝。

---

## `fb` 位图块（可选）

```json
{"v":1,"t":"fb","x":0,"y":0,"w":128,"h":64,"d":"<base64>"}
```

- `d` 解码后是 `stride = ceil(w/8)` 行、每行 `stride` 字节的 1bpp 数据，MSB 在左
- 数据用字节 RLE：重复的 `[count:u8][value:u8]`，count 1–255
- `x=0,y=0` 的块会先清屏；之后每块直接覆盖
- 收到位图后 5 秒内本地字幕渲染让位，适合做“手机投屏”模式
- 单块解码后上限 8192 字节，RLE 数据上限 4096 字节

---

## `hello` / `status` / 心跳

```json
{"v":1,"t":"hello","id":"A1B2C3D4E5F6","fw":"0.1.0","model":"Verta HUD"}
{"v":1,"t":"status","battery":76,"rssi":-54,"fw":"0.1.0","model":"Verta HUD"}
{"v":1,"t":"ping","ts":123456}
```

`battery` 为 -1 表示没有接电池检测。`rssi` 单位 dBm。

UDP 模式下眼镜不会主动发现服务器：它只回复**最近一个给它发过包的地址**（30 秒超时）。
所以服务端要主动推字幕时请用 WebSocket；UDP 主要给“手机直接往眼镜发”的简单场景。

---

## 示例发送端

Python 最小实现（标准库，无依赖）：

```python
import json, socket

def send_udp(ip, text, port=4210):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    msg = {"v": 1, "t": "sub", "id": 1, "k": "final", "txt": text, "ttl": 8000}
    sock.sendto(json.dumps(msg, ensure_ascii=False).encode(), (ip, port))
```

纯文本（兼容旧发送端）：

```python
sock.sendto("你好，世界".encode(), (ip, 4210))
```

WebSocket 发送端见 `tools/translate_server.py`。
