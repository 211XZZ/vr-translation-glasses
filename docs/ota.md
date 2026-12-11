# OTA 更新（Wi-Fi 烧录）

固件内置了一个极小的 HTTP 服务器（端口 80），以后更新不用再插线：

```
GET  /version    当前运行的分区、下一个写入的分区
POST /ota        上传原始固件 verta_glasses.bin
GET  /           设置页（连上 Wi-Fi 后也能改服务器地址，不用重新配网）
POST /save       保存设置并重启
```

> 连上 Wi-Fi 之后，`GET /` 是一个简化版设置页：只改 “Translation server” 的
> WebSocket 地址就行，Wi-Fi 两栏留空表示保持当前网络。以前改地址必须清 NVS
> 重新配网，现在用浏览器打开 `http://<眼镜IP>/` 即可（IP 短按按键在 OLED 上看）。

分区表是 A/B 双系统（`ota_0` / `ota_1`），写坏或新固件起不来时可以回到上一版；旧固件不会被覆盖。

---

## 第一次仍然必须用 USB

OTA 的前提是**板子上已经跑着带 OTA 功能的固件**。新板子/擦除过的板子没有这个服务器，
所以第一次必须插 USB 烧一次：

```bash
cd firmware
source ~/esp/esp-idf/export.sh
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

macOS 上如果看不到 `/dev/cu.usbmodem*`：

1. 换一根**能传数据**的 Type-C 线（很多线只能充电）。
2. ESP32-S3 开发板通常有两个 Type-C 口：一个是 `UART`，一个是 `USB`（原生 USB）。
   优先插 `UART` 口；插 `USB` 口需要固件里启用 USB-Serial-JTAG（本项目未启用）。
3. 按住 `BOOT` 键，点一下 `RST`，再松开 `BOOT`，进入下载模式后再试。
4. 确认端口出现：

```bash
ls /dev/cu.*
```

   应该多出 `/dev/cu.usbmodemXXXX` 或 `/dev/cu.wchusbserialXXXX`。
   如果只有 `Bluetooth-Incoming-Port`，说明系统根本没识别到板子。

---

## 以后更新：一条命令

### 情况 A：眼镜还没配网（开机进 `Verta-XXXX` 热点）

1. 电脑连上热点 `Verta-XXXX`，密码见眼镜屏幕（`vtg-` + 6 位 PIN）
2. 推送（需要眼镜设置页上显示的 6 位 PIN，用 `--pin` 传入或设环境变量 `VTG_PIN`）：

```bash
cd "/Users/apple/Desktop/VR Translation Glasses"
export VTG_PIN=123456
python3 tools/ota_push.py 192.168.4.1
```

### 情况 B：眼镜已经连上家里的 Wi-Fi

先看眼镜 OLED 状态页（短按按键切换），或看路由器后台，拿到它的 IP，然后：

```bash
python3 tools/ota_push.py 192.168.88.42 --pin 123456
```

### 指定其它固件文件

```bash
python3 tools/ota_push.py 192.168.4.1 -f firmware/build/verta_glasses.bin
```

推送前脚本会校验镜像：首字节 `0xE9`、芯片 ID 为 ESP32-S3、app 描述符魔数 `0xABCD5432`，
不对就直接退出；并打印工程名、版本和 sha256。所有请求带 `X-VTG-Pin` 头，上传请求另带
`X-SHA256`（小写 hex）。上传后（包括设备重启导致连接中断）脚本会轮询 `/version` 约 60 秒，
确认新版本（或刚写入的分区）在运行才算成功；仍停在旧分区则提示“很可能已回滚”。

正常输出：

```
image : firmware/build/verta_glasses.bin (1.05 MB)
app   : verta_glasses 1.2.0
sha256: 3f2a...c9e1
device: running=ota_0 next=ota_1
uploading to http://192.168.4.1/ota
   100.0%  1.05 MB / 1.05 MB  412 KB/s
  HTTP 200: {"ok":true,"reboot":true}
waiting for the device to come back (up to 60 s) ...
device: running=ota_1 next=ota_0
OK: device booted from ota_1 (the slot just written); /version does not report an app version

Done. Old firmware stays in the other slot.
```

---

## 失败回滚与兜底热点

固件有两层保护，目标都是“刷坏了也能自己回来”。

### 1. A/B 回滚（bootloader 级）

`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`。OTA 写完的新镜像第一次启动时处于
`PENDING_VERIFY`，app 要跑满约 10 秒才确认（`esp_ota_mark_app_valid_cancel_rollback()`）；
在这之前只要复位（panic、看门狗、拔电），bootloader 会切回上一个分区。

> 代价：OTA 完成后 **10 秒内拔电/复位会被判成“新固件失败”**，自动回到旧版本。
> 想留在新版本，等 10 秒再断电。

### 2. 兜底热点（连不上 Wi-Fi 也能救）

保存的 Wi-Fi 20 秒连不上（密码改了、路由器重启、5 GHz-only、AP 隔离……），设备会
自动开启 `Verta-XXXX` 热点，**同时后台继续重连**；连上后热点自动关闭。屏幕切到
`SETUP` 页显示热点名/密码/地址。

局域网内也可以手动开关：

```bash
curl http://<眼镜IP>/ap        # 打开配网热点
curl http://<眼镜IP>/ap/off    # 关闭
```

### 注意：回滚需要刷一次 bootloader

回滚是 bootloader 的功能，OTA 只写 app 分区，更新不到 bootloader。所以启用它必须用
USB 完整刷一次（`idf.py flash`），之后 OTA 只更新 app，不必再插线。

---

## 它做了什么

1. `esp_ota_begin()` 选中另一个 OTA 分区
2. 分块接收 HTTP body（4 KB 一块），每块 `esp_ota_write()`
3. `esp_ota_end()` 校验镜像（SHA-256 + 格式）
4. `esp_ota_set_boot_partition()` 切换启动分区并重启

安全性：

- 只接受以 `0xE9` 开头的 ESP32 应用镜像，传错文件会直接 400
- 镜像超过 3 MB（分区大小）会 413
- **没有鉴权，只适合局域网**。不要把 80 端口映射到公网。
- 免费 Wi-Fi / 公共网络里，同网段的人理论上可以刷你的板子

---

## 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `cannot reach .../version` | IP 不对，或电脑不在同一网段；AP 模式固定是 `192.168.4.1` |
| `HTTP 404` | 板子上跑的还是旧固件（没有 OTA 服务器），先用 USB 烧一次 |
| `HTTP 400 not an ESP32 image` | 传成了 `bootloader.bin` / 合并镜像；要传 `build/verta_glasses.bin` |
| `HTTP 413` | 镜像超过 3 MB，需要改分区表 |
| 传完黑屏 / 起不来 | 重新上电；A/B 分区会回退。仍不行就 USB 重烧 |
| 传到一半失败 | Wi-Fi 信号差；靠近路由器重试，或改用 AP 模式直连 |

---

## 串口看进度

OTA 时串口会打印：

```
I (12345) ota: update start: 1093312 bytes -> ota_1
I (12345) ota: 10% (109312/1093312)
...
I (13001) ota: update complete (1093312 bytes) -> ota_1, rebooting
```

没有串口也没关系，OLED 会重新出现 `Verta starting...`。
