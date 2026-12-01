# CLAUDE.md — 项目上下文（AI 助手必读）

> 本文件是给 Claude（或其他 AI 助手）的项目记忆，换电脑后从这里恢复全部上下文。
> 详细决策历史与教学安排见 [.claude/memory/](.claude/memory/) 下的文件。

## 项目是什么

**生理信号自适应音乐节奏游戏**（教学项目，授课对象为一名学生客户）：
ESP32 读取玩家心率/HRV + 皮肤电（GSR），实时传给 Unity 4 轨节奏游戏，按玩家生理状态（calm / focused / nervous / frustrated / overloaded）动态调整音符速度/密度/复杂度，Python 做赛后分析。总授课 22 小时（技术 18h + 心理学教师 Nick 4h）。

## 核心文档地图（按此顺序读）

| 文件 | 内容 |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 六层系统架构 v0.4：数据流、JSON schema、状态判断规则、难度调整规则、风险表 |
| [HARDWARE.md](HARDWARE.md) | 硬件 v1.3：每个元件原理/接线/数值用途、接线总表、自检清单、0.1 节厂商资料链接与本地副本 |
| [WIRING.md](WIRING.md) | 面包板接线与首次上机指南（2026-09-07，按厂商资料核对）：micro-USB ESP32 兼容性、各模块实物引脚、9 步上机检查（每步有通过标准）、固件核对与编译结论。差异已回填 HARDWARE.md v1.3。厂商资料已下载到 docs/datasheets/ |
| [TODO.md](TODO.md) | P0–P6 开发任务清单（含验收关卡 🔑） |
| [SCHEDULE.md](SCHEDULE.md) | 授课日历（注意：仍是繁体+旧版硬件描述，客户版 PDF 已发） |
| [firmware/](firmware/) | **已实现的数据采集固件 v0.2.0**（PlatformIO），含 README 和串口协议 |
| [experiment/](experiment/) | 数据采集与分析（L1 起）：`data_gathering/record.py` 采一场并打标签 → `sessions/` + `sessions.csv`；`analysis/` 01 每场汇总 + 02 特征×标签相关，`prompts.md` 学生用 AI 分析的提示词；`results/` 按类别与命名规范存产物。**结构与命名规范不改**，README 有三条规矩 |
| [model_lab/](model_lab/) | **假数据模型演练室**（L5）：01 造实验 1 格式假数据（真相埋在 `fake_data/_TRUTH.md`）→ 02 质量 → 03 假说 H1–H5 → 04 8 模型×3 验证 → 05 体检 → 06 回放 + 导出 `stress_model.json`。fake_data/ 与 outputs/ 不入 git |
| [WIRELESS.md](WIRELESS.md) | 无线连接设计 v0.1（L5）：采集版/游戏版两个固件环境、ESP32 SoftAP + UDP、BioLink v1 协议、Unity 端设计、测试计划。参考实现 `firmware/tools/fake_device_udp.py` + `udp_probe.py`（已本机测试）；固件与 Unity 由学生按 L5 提示词实现 |
| [unity/](unity/) | Unity 端：SETUP.md（建工程步骤+协作流程）、GAME_DESIGN.md（游戏设计基准，🗣️标记待客户定案项）、tools/chartgen.py（音乐→节拍→谱面JSON，已验证可用） |
| [lessons/](lessons/) | 每堂课的材料。L0_导论课.md = 首课会议指南：五阶段项目框架（目标→硬件管线→实验→模型验证→游戏整合，研究轨与构建轨并行）、决策清单 D1–D5（当场定）、§5 游戏设计开放问题 G1–G5（参考游戏/最小机制/按键数/情绪→难度杠杆/奖励与正向反馈，**只讨论不定案**，学生带提案到 L1）与决策记录表。S2-S5_决策清单.md = S2–S5 全部待定决策（教师内部 + Nick 对齐用，每项标"先由谁谈"，**不直接发学生**；§0 是发 Nick 的对齐摘要）。L1_硬件课.md = L1 线下课主持脚本（2026-09-10 改版）：0:00–0:20 游戏提案定案 G1–G5 + Demo A–E 开发时程现场填表 → vibe coding 自行探索（clone + T1/T2 + 首次 commit）→ 硬件走读 40 分钟，她开着 WIRING.md 当参照自己接线（固件教师预烧）→ 讲 calibrate 做什么 → live_dashboard → record.py 采一场 → 收尾：下次课 Unity + 作业（玩游戏采数据打标签、让 AI 找相关性）。**开完会要把决策记录回填进相关文档**。L2_Unity课.md = L2 线上课主持脚本（2026-09-17）：上周作业代码答辩 + 讨论数据流怎样更精确对齐 → 装机确认（Mac 上的 Unity/Xcode/仓库）→ Unity 基础界面导览（含"场景是代码生成的，改完要不要 Build All Scenes"这条项目专属规矩）→ 她试玩已实现的完整节奏游戏（`wearable_assisted_music_game` 独立仓库，v0.1.0，四手势+连击特效+谱面编辑器都已做好）并列改动清单 → vibe coding 热身改动 + 主线任务写 `TouchGestureInput`（游戏目前只有鼠标输入，触屏还没写，是 M4 的核心缺口）→ 收尾把游戏构建到她的 iPhone（达标线是"工具链打通、画面能跑"，触屏手感可留作业）。L4_数据分析与自适应难度课.md = L4 **学生讲义**（第二人称，可直接发学生；教师倾向/参考答案/代码风险全在 L4_教师备课.md，**不发学生**）。三件事一条线：① 她自己的分难度数据找趋势 + 压力检测方法阶梯 M1 阈值 → M2 加权分数+滑动窗口+防抖 → M3 个人基线异常 → M4 SCR 峰计数 → M5 逻辑回归/决策树（按场交叉验证）→ M6 聚类 → M7 事件相关平均；② 自适应难度：先搭共用骨架（随机 ±1/10 秒难度来源 = 将来的 sham 对照、小节边界 + ≥leadTime 生效、NoteSpawner 生成时过滤、分数按实际音符算、设置 ADAPTIVE/STRATEGY/DIFFICULTY BAR、难度条、日志），再把三种做法当插件逐个试：「减」LAYER 最难谱面按拍位分层 →「换」SWITCH 多难度谱面切换 →「加」GENERATE 按 BPM/起音点补音符（做成开局生成满档谱面 + 过滤，不做运行时插入），同一测试流程比较后定实验用哪种；③ 5 位朋友固定难度实验（被试内、拉丁方）。配套 L4_实验方案模板.md（学生填，交教师+Nick 审）与 L4_提示词_中英双语.md（A0–A8 / B0–B8 / C0–C5）。L5_课程讲义.md = L5 学生讲义：① 实验 1 复盘（R0–R3 + 附录 A 实验报告结构，正式版 11 月初）② model_lab 30 分钟演练（M1–M3）③ 无线连接（F0–F2 固件、U0–U4 Unity）④ 5 份技术报告 + 结业报告（D1–D4；结业报告 Word 在 ai_wearable/ 根目录，必须学生自己写）；L5_教师备课.md 不发学生 |

## 硬件定稿（v0.4，2026-09 确定，勿再用旧方案）

- **PulseSensor**（GPIO35，PPG 波形）= 游戏实时心率主力
- **AD8232 心电**（GPIO32 + LO± 27/14）= HRV 金标准，校准段/实验段用
- **思知瑞 GSR 皮肤电模块**（GPIO34，⚠️必须 3.3V 供电；3 针 GND/VCC/ADC，无电位器，**不是 Grove**）= 快速情绪通道，主力实时信号
- **MPU6050**（I2C 0x68，GPIO21/22）= 运动门控（关键防线）
- **裸 MAX30100**（I2C 0x57，同总线）= 选配，默认停用（多数板需改上拉电阻）
- 历史：曾计划 Gravity MAX30102(SEN0518) 与 LIS2DH，**已移除**——SEN0518 心率 4 秒才更新且无 HRV

固件统一心率 `hr` 按 **ECG > PPG > MAX30100** 优先级融合；HR 逐跳更新，RMSSD（HRV）在主线数据流中。

## 关键设计决策（不要重新讨论，已定案）

1. **传输**：USB Serial 115200 NDJSON 为主线（P2 课堂会正式比较三方案，但 Serial 是默认答案）；`ITransport` 抽象保留 UDP/BLE 切换空间
2. **双时间尺度**：GSR 负责秒级快速反应，HR 在 30 秒窗口评估慢速趋势；RMSSD 初版只记录不进状态规则
3. **状态判断**：规则式 first-match（见 ARCHITECTURE §5.2）+ 防抖动（8 秒最短停留、连续 3 次确认、迟滞 0.85、质量/运动闸门）
4. **难度调整**：focused 状态不动难度（心流保护）；EMA 平滑 + 10 秒冷却 + 小节边界应用 + 硬边界 clamp
5. **实验必须有对照组**：adaptive / fixed / sham 三模式 + 每场后主观量表（没有标签无法做监督分类）
6. **一切生理特征用相对基线变化量**（30 秒静息校准），绝不用绝对值
7. Unity 判定用 `AudioSettings.dspTime`，不用 `Time.time`；串口接收在后台线程 + ConcurrentQueue，线程内禁碰 Unity API

## 教学模式（重要，影响所有课程材料的写法）

- **学生零编程基础**，全项目用 vibe coding：她指挥 AI 写代码，自己负责需求、验收、决策
- **学生用的 AI 编程助手是 OpenAI Codex 的 VSCode 扩展**（`openai.chatgpt`，ChatGPT 账号登录），教师用 Claude Code。Codex 自动读的是 `AGENTS.md`，因此仓库根目录放了 AGENTS.md 指向本文件；给学生的材料里工具名一律写 Codex，提示词两边通用
- **代码答辩制度**：每课后作业以 git commit 交付 → 技术教师人工 code review + 当面提问 → 答不出"这段在干嘛"就回炉。学生靠与 AI 紧密沟通准备答辩（逐段讲解→AI出预测考题→自答→AI批改）
- 学生手册：[lessons/vibe_coding_入门.md](lessons/vibe_coding_入门.md)（装机、提问基本功、git、答辩四步法、硬件学习提示词模板）
- L0 作业核心（**纯 AI 助手作业，不写代码不碰 git**，交付发文件）：用 AI 学懂 HARDWARE.md 全部 6 样硬件并写自己话笔记 + G1–G5 游戏设计提案；L1 开场快问快答 + 收尾提案反馈
- L1 线下才开始 vibe coding 本体：她 git clone 本仓库，**只给 README/md 文档不讲课**，用 AI 读懂仓库、做第一次 commit；课上跑通 校准 → live_dashboard → experiment/data_gathering/record.py 采一场；L1 作业 = 玩情绪起伏大的游戏采 ≥6 场 + rest 对照、打标签、用 experiment/analysis 两个脚本 + prompts.md 让 AI 找相关性、写报告、git 交付；L2（9/17）开头第一次代码答辩，L2 起做 Unity Demo A（课前装好 Unity）
- **给学生写材料时**：假设零基础、多用比喻、给可直接复制的提示词模板

## 语言与沟通约定

- 用户（技术教师）中英混用，**文档一律简体中文**（SCHEDULE.md 尚未转换）
- 给客户的交付物走 Word/PDF（本机有 MS Word COM 可自动转换）
- 用户邮箱 alexmansonlu@gmail.com；心理学教师 Nick（负责 4h 线下课 + 实验督导）

## 当前状态与下一步

- ✅ 架构/硬件/排程文档齐全；固件 v0.2.0 已写完（**未上机验证**）
- ✅ unity/ 目录就绪：建工程指南、游戏设计文档（导论课用）、谱面生成器 chartgen.py（已端到端验证）
- ✅ experiment/ 就绪：record.py + 01/02 分析脚本（合成数据验证过，未接真机）
- ⏭️ L1（9/11）后：把 G1–G5 定案与 Demo A–E 时程回填 GAME_DESIGN.md §3/§6 与 TODO.md P3；按时程改版 SCHEDULE.md（简体化）并重发客户版 PDF
- ⏭️ 下一步：① 硬件到手后跑 HARDWARE.md 第 10 节自检清单（重点第 8 项心率融合切换、第 9 项双路 RMSSD 一致性）；② 用户按 unity/SETUP.md 建 Unity 工程后即可开始写 C# 脚本（Unity 工程未建立不阻塞脚本编写）；③ 导论课用 GAME_DESIGN.md 第 6 节讨论清单与客户定案
- 待确认事项见 ARCHITECTURE.md §7.3（传输选型正式定案、阈值 pilot 校正、佩戴位置等）

## 常见坑（已踩过/已预防，别再犯）

- GSR 接 5V 会超 ESP32 ADC 量程（可能损伤引脚）→ 必须 3V3
- 模拟传感器必须接 ADC1（GPIO32-39），ADC2 与 Wi-Fi 冲突
- MPU6050 上电默认睡眠模式，必须写 PWR_MGMT_1=0 唤醒（固件已处理）
- Unity `System.IO.Ports` 需 Api Compatibility Level = .NET Framework
- 游玩按键的肌电会干扰 ECG → `hr` 自动降级到 PPG 属正常现象
- AD8232 贴片电极是耗材，采集前要补购
