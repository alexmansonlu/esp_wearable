# WIRELESS.md — 无线连接设计：ESP32 ↔ iPad / iPhone（v0.1，2026-10-22）

> **一句话**：游戏要在 iPad / iPhone 上边玩边读传感器，USB 串口就走不通了。本文件设计"游戏版"连接：ESP32 自己开一个 Wi-Fi 热点，iPad 连上去，双方用 UDP 收发和串口**同一种 JSON**。
>
> **状态**：协议已定稿为 BioLink v1；电脑端两个 Python 参考实现已写好并在本机测试通过（正常 / 5% 丢包 / 设备重启自动重连 / 游戏崩溃后设备超时停发）。**固件端和 Unity 端还没写**——由学生在 L5 之后用 Codex 实现，提示词在 [lessons/L5_课程讲义.md](lessons/L5_课程讲义.md) 第三部分。
>
> 和已定案决策的关系：ARCHITECTURE.md 定的是"USB Serial 为主线，`ITransport` 抽象留 UDP/BLE 空间"。数据采集（实验）继续走串口不变；本文件就是当年预留的那个 UDP 分支，用在"拿 iPad 玩"的场景。

---

## 1. 两个固件版本：同一份代码，两个编译环境

| | **采集版 collect**（现在这版） | **游戏版 play**（新） |
|---|---|---|
| 用途 | 做实验、采数据集（Mac 上 `record.py`） | 戴着玩游戏（iPad / iPhone 上的 Unity） |
| 连接 | USB 串口 115200 | Wi-Fi 热点 + UDP（串口同时输出一份，方便排错） |
| 数据 | bio 10 Hz + beat + 可开 100 Hz raw 波形 | bio 10 Hz + beat（**不发 raw**，iPad 用不上） |
| 下行指令 | 纯文本 `calibrate` / `raw on` / `ping` | JSON `{"cmd":"hello"}` 等（见 §3），也兼容纯文本 |
| 供电 | 电脑 USB | 充电宝 / 锂电池（Wi-Fi 比串口费电） |
| 固件版本号 | `0.3.0-collect` | `0.3.0-play` |

**为什么不复制一份代码改成游戏版**：传感器读取、心跳检测、校准、特征计算这些代码两版完全一样。复制两份，以后修一个心跳检测的 bug 要改两遍，迟早改漏。所以只把"**数据从哪条路出去、指令从哪条路进来**"抽成一个小接口（`Link`），两个版本各实现一个：

```
            传感器 → 心跳检测 → 校准 → 特征计算 → 组 JSON         ← 两版共用，一行不改
                                                   │
                                          link.send(一行 JSON)
                                         ┌─────────┴─────────┐
                                    SerialLink              UdpLink（+ 串口镜像）
                                   （collect 版）              （play 版）
```

`platformio.ini` 里两个环境，用编译开关选：

```ini
[env:collect]                       ; 采集版：和 0.2.0 行为完全一样
build_flags = -D LINK_MODE=0
[env:play]                          ; 游戏版
build_flags = -D LINK_MODE=1
```

> ⚠️ **实验 1 的数据还在采 / 刚采完**：动采集固件之前，先在 git 上给现在的版本打标签（`git tag fw-0.2.0-exp1`）。重构后的 collect 版必须先通过 §6 的 W1 验收（`sensor_check.py` 和 `record.py` 照常工作、输出列不变），才能用来采新数据。

---

## 2. 传输方式怎么选

| | **Wi-Fi 热点 + UDP（推荐）** | Wi-Fi 连家里路由器 + UDP | 蓝牙 BLE |
|---|---|---|---|
| 怎么连 | ESP32 开热点 `BioBand-XXXX`，iPad 在"设置 → Wi-Fi"里连上它 | ESP32 和 iPad 连同一个路由器 | iPad App 里扫描、配对 |
| 要配置什么 | 什么都不用，IP 固定 `192.168.4.1` | 固件里写死家里 Wi-Fi 密码；IP 会变，要想办法找到它 | 无 |
| Unity 端难度 | 低：C# 自带 `UdpClient`，iOS 上能用 | 低（但"找到 ESP32 的 IP"这一步麻烦，见下方 iOS 坑 ②） | **高：Unity 没有现成的 iOS 蓝牙接口**，要写原生插件或买插件 |
| 延迟 | 5–30 ms | 5–50 ms（路由器多一跳） | 30–100 ms |
| 缺点 | iPad 连着 BioBand 时**上不了网**（iPhone 可以走蜂窝） | 换个地方（学校、朋友家）就要重新改固件里的密码 | 开发量大、排错难 |
| 结论 | **v1 用这个** | 作为可选项写在固件里（`WIFI_MODE=STA`），默认不用 | 以后有时间再做的 v2（省电、不用切 Wi-Fi） |

### iOS 上三个必须知道的坑

1. **"本地网络"权限**（iOS 14 起）：App 第一次和局域网设备通信时，系统会弹窗"允许查找本地网络上的设备吗？"。App 的 `Info.plist` **必须有 `NSLocalNetworkUsageDescription`**（一句说明文字），否则包可能被静默拦截、什么错都不报。Unity 不会自动加，要写一个构建后处理脚本加进去（§5.4）。用户点了"不允许"，以后要去"设置 → 隐私 → 本地网络"里打开。
2. **不要用广播 / 组播找设备**：iOS 上收发广播、组播需要苹果单独审批的 `multicast` 权限。所以协议设计成**游戏主动给固定 IP 发单播 hello**，不靠广播"喊一声谁在"——这也是选热点模式的原因之一（IP 永远是 `192.168.4.1`）。
3. **App 切到后台，网络会被暂停**：回到前台时要能自动重连。协议里的"2 秒没包就重新 hello"正好处理这件事。

---

## 3. BioLink v1 协议

### 3.1 网络参数

| 项目 | 值 |
|---|---|
| ESP32 热点名 | `BioBand-XXXX`（XXXX = MAC 地址后 4 位，多块板子不会撞名） |
| 热点密码 | `biorhythm`（写在 `config.h`，至少 8 位） |
| ESP32 IP | `192.168.4.1`（热点模式固定） |
| 端口 | ESP32 监听 UDP **4210**；游戏端用系统随便分配的端口 |
| 格式 | **一个 UDP 包 = 一个 JSON 对象**（UTF-8，只有 ASCII），和串口的 NDJSON 一行一条完全对应 |
| 同时连接 | 只服务 1 个游戏端；新的 hello 会接管（旧的停止接收） |

### 3.2 消息

**下行（游戏 → ESP32）**

| 消息 | 什么时候发 | ESP32 的反应 |
|---|---|---|
| `{"cmd":"hello","app":"rhythm","proto":1}` | 想连接时；没连上或断线时**每 1 秒**重发 | 记住发送方地址，回 `hello_ack`，开始以 10 Hz 发数据 |
| `{"cmd":"ping","c":<游戏端毫秒时间>}` | 连上后**每 1 秒** | 回 `pong`，把 `c` 原样带回（游戏端用它算往返延迟 RTT） |
| `{"cmd":"calibrate"}` | 玩家点"校准" | 开始 30 秒静息校准，回 `calib started`，完成时发 `calib done` |
| `{"cmd":"bye"}` | 玩家关掉传感器 / 退出 | 停止发送，回到等待状态 |

**上行（ESP32 → 游戏）**

| 消息 | 例子 | 频率 |
|---|---|---|
| 握手回应 | `{"type":"hello_ack","proto":1,"fw":"0.3.0-play","device":"BioBand-1A2B","calib":0,"hz":10}` | 每次 hello |
| 特征 | 和串口 bio 一样（ARCHITECTURE §3.1），**精简模式**：去掉 `gsr_raw` / `hr_m` / `fw`，约 230 字节 | 10 Hz |
| 心搏 | `{"type":"beat","src":"ppg","t":10412,"ibi":812}` | 每跳一条 |
| 校准 | `{"type":"calib","started":1}` / `{"type":"calib","done":1,"gsr_base":1650.2,"hr_base":72.5}` | 事件 |
| 延迟回应 | `{"type":"pong","c":1792664989910,"t":10430}` | 每次 ping |
| 错误 | `{"type":"err","msg":"unknown cmd","cmd":"xxx"}` | 事件 |

数据量：约 230 字节 × 10 包/秒 + 心搏 ≈ 2.5 KB/秒，对 Wi-Fi 来说几乎为零。

### 3.3 两边的状态机

```
游戏端（BioLink）                                         ESP32（游戏版固件）

 OFF ──设置里打开──→ SEARCHING ──收到 hello_ack──→ CONNECTED      IDLE（不发数据）
  ▲                    ▲  每1秒发hello              │ 每1秒ping        │ 收到 hello
  │                    │                           │                 ▼
  │                    └──── LOST ←──2秒没收到任何包─┘             STREAMING（10 Hz 发 bio）
  └─────── 设置里关掉（先发 bye）──────────────────────┘                │ 5 秒没收到任何下行消息
                                                                       │ 或收到 bye
                                                                       ▼
                                                                     IDLE
```

| 常量 | 值 | 为什么 |
|---|---|---|
| 游戏端：断线判定 | 2 秒没收到任何包 | 10 Hz 下 2 秒 = 连丢 20 包，正常 Wi-Fi 不会；比 1 秒稳，比 5 秒反应快 |
| 游戏端：重发 hello | 每 1 秒 | ESP32 重启后 1 秒内就能重新连上 |
| ESP32：客户端超时 | 5 秒没收到下行消息 | 游戏崩溃 / 切后台后，ESP32 不再对着空气发包；比游戏端的 2 秒长，避免两边同时判断线 |

### 3.4 丢包、延迟、时间对齐

- **丢包**：看 `seq`。缺号 = 丢包。`seq` 变小 = ESP32 重启了，统计清零重新算。
- **延迟**：`ping` / `pong` 的往返时间 RTT。热点模式下通常 < 30 ms。
- **时间对齐（游戏版的一大好处）**：采集实验时，传感器时间在 Mac 上、游戏时间在 iPad 上，两台设备要靠"自动设置时间"对齐。游戏版里**每个 bio 包都在 iPad 上被打上接收时间**（`rx_unix_ms` + 当时的 `AudioSettings.dspTime`），和游戏日志用的是同一个时钟——以后可以直接在 iPad 上把"生理 + 游戏"记在一起，不再有两台设备对时间的问题。误差 ≈ 单程延迟（约 RTT 的一半，十几毫秒），对 10 Hz 的生理信号可以忽略。

### 3.5 参考实现（已测试）

| 文件 | 扮演谁 | 用法 |
|---|---|---|
| [firmware/tools/fake_device_udp.py](firmware/tools/fake_device_udp.py) | 假 ESP32 | `python firmware/tools/fake_device_udp.py`；回车 = 切换"紧张"，`--loss 0.05` 模拟丢包 |
| [firmware/tools/udp_probe.py](firmware/tools/udp_probe.py) | 假游戏端 | `python firmware/tools/udp_probe.py --host 127.0.0.1 --seconds 20`；结束时给 PASS / FAIL |

两个都只用 Python 标准库。**真固件的行为要和 fake_device 一样；Unity 的 BioLink 的行为要和 udp_probe 一样**——写代码时把对应的 Python 文件给 Codex 看，让它"照着这个翻译成 C++ / C#"。

本机测试记录（2026-10-22，Mac）：正常 6 秒 PASS（10.2 包/秒，丢包 0%，RTT 1 ms）；`--loss 0.05` 时丢包统计 6.25% → 正确 FAIL；第 3 秒杀掉假设备、第 6 秒重启 → probe 判 LOST 后自动重连成功；probe 被强制杀掉后假设备 5 秒超时停发。

---

## 4. 固件端（游戏版）设计

| 改动 | 内容 |
|---|---|
| `include/link.h`（新） | `Link` 接口：`begin()` / `send(const char* line)` / `poll(回调)`；`SerialLink` 和 `UdpLink` 两个实现 |
| `src/main.cpp` | 所有 `Serial.print*` 输出 JSON 的地方改成 `link.send(...)`；`handleCommand` 改为同时接受纯文本和 `{"cmd":...}` JSON；新增 `hello` / `bye`；`ping` 回应带上 `c` |
| `include/config.h` | `LINK_MODE`（0 串口 / 1 UDP）、`WIFI_MODE`（AP / STA）、热点名前缀、密码、端口 4210、客户端超时 5000 ms；STA 模式的家庭 Wi-Fi 名和密码（**不要 commit 真密码**，放在不入 git 的 `secrets.h`） |
| `platformio.ini` | `[env:collect]` 和 `[env:play]` 两个环境 |
| 状态灯 | 板载 LED（GPIO2）：慢闪 = 热点开着等连接；常亮 = 正在发送；快闪 = 校准中 |
| boot 行 | 加 `"variant":"play"` 和热点名，串口里一眼看出烧的是哪一版 |

注意事项：
- **三路模拟传感器都在 ADC1**（GPIO32/34/35），开 Wi-Fi 不冲突（ADC2 才冲突）——硬件当初就是这么选的。
- Wi-Fi 发射时电流有尖峰，可能给模拟读数加一点噪声：§6 的 W3 专门比较两版静坐时 GSR / PPG 的噪声。
- `loop()` 里继续不准用 `delay()`；UDP 收包用非阻塞的 `parsePacket()`。
- 游戏版仍然在串口输出同样的数据：插着 USB 时可以用 `live_dashboard.py` 同时看，排错方便。

---

## 5. Unity 端设计（`wearable_assisted_music_game` 仓库）

### 5.1 文件

| 文件（`Assets/_Game/Scripts/Bio/`） | 职责 |
|---|---|
| `BioPacket.cs` | 和 bio JSON 一一对应的数据类（`JsonUtility` 解析） |
| `IBioTransport.cs` | 接口：`Start()` / `Stop()` / `Send(string)` / `TryDequeue(out string line)` |
| `UdpBioTransport.cs` | `UdpClient` + **后台线程收包** → `ConcurrentQueue<string>`；线程里只收字节、记接收时间，**不碰任何 Unity API** |
| `MockBioTransport.cs` | 不连任何设备，直接产生假数据（按住空格 = 紧张），编辑器里随时能测界面 |
| `BioLink.cs` | 唯一入口（单例，`DontDestroyOnLoad`）：状态机（§3.3）、hello / ping / 断线重连、统计（包率、丢包率、RTT、最后一包距今）、最近 60 秒的历史数据、事件 `OnPacket` / `OnStateChanged`；App 切后台时关闭 socket，回前台重新 hello |
| `BioStatusBadge.cs` | 小圆点 + 文字：灰 = 关、黄 = 搜索中、绿 = 已连接（显示包率）、红 = 断线 |
| `LineGraph.cs` | 继承 `MaskableGraphic` 的简单折线图（不需要装插件） |
| `SensorTestPanel.cs` + `Editor/SensorTestSceneBuilder.cs` | 传感器测试页（场景由代码生成，**改完要 Build All Scenes**） |
| `Editor/IosLocalNetworkPostBuild.cs` | 构建 iOS 时往 `Info.plist` 加 `NSLocalNetworkUsageDescription` |

### 5.2 设置菜单与"关掉时什么都不变"

设置里加一行 **SENSOR**：`OFF / WIFI / LOCALHOST / MOCK`（存进 `GameSettings`）。

| 选项 | 连谁 |
|---|---|
| OFF（默认） | 不创建 BioLink、不开 socket、不显示状态点——**游戏和现在一模一样** |
| WIFI | `192.168.4.1:4210`（真 ESP32） |
| LOCALHOST | `127.0.0.1:4210`（电脑上跑 `fake_device_udp.py`，Mac 编辑器里测试用） |
| MOCK | 不联网，`MockBioTransport` 假数据 |

"OFF 时什么都不变"的保证方式：BioLink 只在 SENSOR ≠ OFF 时才被创建；游戏其他代码只通过 `BioLink.TryGet(out var link)` 访问，OFF 时拿不到就跳过。

### 5.3 传感器测试页（SENSOR TEST）

主菜单加一个按钮进入。页面内容：

```
┌──────────────────────────────────────────────────────────────┐
│ ● CONNECTED  BioBand-1A2B  fw 0.3.0-play   10.0 包/秒  丢包 0.3%  RTT 18 ms │
│ [连接/断开]  [校准]   quality: ●心率 ●皮肤电 ●基线       最后一包 0.1 秒前 │
├──────────────────────────────────────────────────────────────┤
│ hr  (bpm)      ～～～～～～～～～～～～～～～～～～～～～  77.8          │
│ gsr_delta      ＿＿＿＿／￣￣＼＿＿／￣￣￣￣＼＿＿＿＿＿  0.183         │
│ gsr_slope      ……                                     1.25          │
│ rmssd_p (ms)   ……                                     41.5          │
│ acc (g)        ＿＿＿＿＿＿＿＿＿＿＿＿＿＿＿｜＿＿＿＿＿  0.012         │
├──────────────────────────────────────────────────────────────┤
│ 最新原始 JSON：{"type":"bio","seq":1043,...}                    │
└──────────────────────────────────────────────────────────────┘
```

五条曲线各自独立的纵轴（不同单位不放在一张图里），横轴是最近 30 秒，右边显示当前数值；无效值（-1）画成断开的空隙而不是掉到 -1。

### 5.4 iOS 构建设置

- `Info.plist` 加 `NSLocalNetworkUsageDescription`："需要连接 BioBand 传感器以读取心率和皮肤电"（由 `IosLocalNetworkPostBuild.cs` 自动加）
- 第一次连接时 iPad 会弹本地网络权限窗——**点允许**
- 玩之前：iPad"设置 → Wi-Fi"连上 `BioBand-XXXX`（提示"无互联网连接"是正常的）

---

## 6. 测试计划（每一步过了再做下一步）

| # | 测什么 | 怎么测 | 通过标准 |
|---|---|---|---|
| W0 | 协议本身 | 电脑上 `fake_device_udp.py` + `udp_probe.py --host 127.0.0.1` | PASS（已完成 ✅） |
| W1 | 重构后的采集版没坏 | 烧 `env:collect`，跑 `sensor_check.py`、`record.py` 采 1 分钟 | 自检全 ✅；bio.csv 列名和 0.2.0 完全一样 |
| W2 | 游戏版固件 | 烧 `env:play`，Mac 连 `BioBand-XXXX`，`udp_probe.py --seconds 300 --calibrate` | 5 分钟 PASS：≥ 9 包/秒、丢包 < 1%、RTT p95 < 100 ms；校准能完成 |
| W3 | 开 Wi-Fi 后读数变吵了吗 | 两版各静坐 2 分钟，比较 `gsr` 和 PPG 的标准差 | 游戏版噪声不超过采集版的 1.5 倍 |
| W4 | 断线恢复 | probe 跑着时：按 ESP32 的 EN 键重启；把板子拿到隔壁房间再拿回来 | 自动重连，不用重启程序 |
| W5 | Unity 编辑器 | SENSOR = LOCALHOST + `fake_device_udp.py`；= MOCK | 测试页曲线实时动；回车切紧张能看到 gsr_delta 上升；SENSOR = OFF 时游戏和原来完全一样 |
| W6 | iPad 真机 | iPad 连 BioBand，SENSOR = WIFI | 测试页 5 分钟稳定绿灯；切到后台 10 秒再回来能自动重连 |
| W7 | 边玩边收 | 打一首歌，同时 SENSOR = WIFI | 判定手感和 OFF 时没区别（不掉帧）；状态点一直是绿的 |

---

## 7. 风险

| 风险 | 后果 | 对策 |
|---|---|---|
| 重构采集固件时改坏了实验数据格式 | 实验 1 的新旧数据对不上 | 先打 git tag；W1 验收通过才用新版采数据 |
| iPad 拒绝了本地网络权限 | 一直连不上，也不报错 | 测试页显示提示："连不上？检查 设置 → 隐私 → 本地网络" |
| iPad 自动切回家里 Wi-Fi | 断线 | 在 Wi-Fi 设置里关掉家里网络的"自动加入"，或玩时只开 BioBand |
| Wi-Fi 噪声影响模拟读数 | 皮肤电、心率变吵 | W3 测量；必要时降低发射功率 `WiFi.setTxPower(...)` |
| 充电宝自动断电（电流太小被判"充满"） | ESP32 突然断电 | 选有"小电流模式"的充电宝，或用锂电池 + 充放电模块 |
| 多块 BioBand 在同一个房间 | 连错设备 | 热点名带 MAC 后 4 位；测试页显示设备名 |

## 8. 以后可以做的

- 游戏里同时记录生理数据（bio 包 + 游戏日志写进同一个文件夹）→ 不需要 Mac 也能做实验
- 把 model_lab 06 导出的 `stress_model.json` 接进 `BioStateEstimator`，SENSOR 数据驱动自适应难度（替换 L4 的随机难度来源）
- BLE 版（v2）：不用切 Wi-Fi、更省电，但 Unity 要写 iOS 原生蓝牙插件
