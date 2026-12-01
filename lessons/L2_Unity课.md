# L2 Unity 课 — 主持脚本（线上，约 2.5 小时）

> 9/17（三）线上。目标：上周作业代码答辩 + 讨论实验数据流怎样更清晰；她在 Mac 上装好 Unity/Xcode、拿到游戏仓库；走一遍 Unity 基础界面；自己试玩已经做好的节奏游戏（4 轨、四种手势、连击特效、谱面编辑器都已实现）并列一张"我想改什么"清单；挑清单里的项目 + **给游戏接上触屏输入（TouchGestureInput，M4 的核心任务）**用 vibe coding 让 Codex 改代码；收尾把游戏构建到她自己的 iPhone 上跑起来。
> 对应文档：[wearable_assisted_music_game/README.md](../../wearable_assisted_music_game/README.md)、[GAME_DESIGN.md](../../wearable_assisted_music_game/GAME_DESIGN.md)（§8 输入架构、§10 里程碑、M4）、[CHANGELOG.md](../../wearable_assisted_music_game/CHANGELOG.md)（v0.1.0 已实现什么）、[EDITOR_GUIDE.md](../../wearable_assisted_music_game/music_project/EDITOR_GUIDE.md)（谱面编辑器）、[STUDENT_SETUP_MAC.md](../../wearable_assisted_music_game/STUDENT_SETUP_MAC.md)（课前发她）、experiment/README.md + analysis/prompts.md（上周数据答辩用）。
> 产出：上周实验报告过关或列出补采清单；她的 Mac 上跑通游戏；一份她自己的"想改清单"；至少一次 vibe coding 改动 + git commit；游戏首次装进她的 iPhone（哪怕触屏还不完美）。

**重要背景（教师预先知道即可，不必对她强调成"问题"）**：游戏目前只有鼠标输入（`MouseGestureInput`）和一个测试用的自动播放输入（`AutoPlayInput`），**触屏输入 `TouchGestureInput` 还没写**（GAME_DESIGN.md §8 标注"later"，CHANGELOG 写的是"touch to follow for iOS"）。这意味着今天装到 iPhone 上，如果触屏还没接好，游戏能装上、能跑，但摸屏幕可能没反应。所以今天刻意把"接上触屏输入"设计成她这周最主要的 vibe coding 任务，而不是随便挑一个视觉改动——写不完是正常的，装到手机上能看到画面、能验证整条工具链通了，就已经是这堂课的达标线；触屏手感留到作业/L3 继续磨。

**教师备课时读代码/设置确认的三件事（查了工程文件，不是猜的）**：
1. `Assets/_Game/Editor/GameplaySceneBuilder.cs` 第 89–96 行现在是**写死**把 `MouseGestureInput` 传给 `JudgmentSystem`/`HitFeedback` 的 `inputSource`——`TouchGestureInput` 写完了也不会自动生效，必须改这段接线，思路照抄旁边 `AutoPlayInput`"先建好物体、按需启用"的写法
2. `ProjectSettings.asset` 里 `defaultScreenOrientation` 现在是 **Auto Rotation**，四个方向全部允许——这是 Unity 新工程没人动过的默认值，不是特意设的。游戏是按横屏设计的（GAME_DESIGN.md §2），今天必须锁定成单一横屏方向，否则真机上转一下手机版面就乱了
3. `activeInputHandler` 已经是"新版 Input System"（项目用的是 Input System 1.20），意味着 `TouchGestureInput` **只能**用 `UnityEngine.InputSystem` 的触屏 API（`Touchscreen` / `EnhancedTouch`），不能用很多教程里那种老式 `Input.touches`——那套 API 在这个项目里是关掉的，写了不报错但永远读不到触摸

---

## 0. 会前准备

**教师**
- [ ] 提前 2–3 天把 [STUDENT_SETUP_MAC.md](../../wearable_assisted_music_game/STUDENT_SETUP_MAC.md) 发她，提醒 Xcode 下载很大、越早装越好
- [ ] 确认 GitHub 仓库 `alexmansonlu/wearable_assisted_music_game` 对她可读（私有的话先加她为 collaborator，问她要 GitHub 用户名）
- [ ] 自己电脑上把 `main` 分支跑一遍：clone 到干净目录 → Unity 打开 → Play 能玩 → 确认没有本地专属的坑
- [ ] 读她上周发来的 `experiment/results/reports/<日期>_L1_homework.md` 和 sessions.csv，心里有数她采了几场、相关性大致长什么样，想好 2–3 个追问
- [ ] 自己走一遍「File → Build Settings → 切到 iOS → Build」到「Xcode 打开、签名、装上自己测试机」的流程，注意此刻卡在哪一步、要多久，好安排今天的时间预算
- [ ] 准备 2–3 个"改动清单"的备选项自己心里有底（如果她当场想不出来，可以抛给她挑，不能替她决定）：比如换判定颜色、换连击特效触发的连击数、加一首她喜欢的歌进谱面编辑器、调音符下落速度默认值

**学生**（按 STUDENT_SETUP_MAC.md 课前装好）
- [ ] Unity Hub + Unity 6000.3.24f1（含 iOS Build Support 模块）
- [ ] Xcode（App Store，已打开过一次、装完额外组件）
- [ ] git；已经把 `wearable_assisted_music_game` clone 下来，Unity 打开能 Play
- [ ] iPhone 开发者模式已打开；带一根能传数据的数据线
- [ ] 上周作业交付：sessions.csv + results/（图、汇总、报告）已 commit + push

---

## 1. 时间表

| 时间 | 环节 | 内容 |
|---|---|---|
| 0:00–0:30 | **上周作业答辩 + 数据流讨论（§2）** | 讲一张图、一个相关系数 → 讨论怎样让以后的数据采集更精确对齐 |
| 0:30–0:40 | **装机确认（§3）** | 检查 Unity/Xcode/仓库，卡住的现场修 |
| 0:40–1:00 | **Unity 基础界面导览（§4）** | Hierarchy / Inspector / Console / Play；讲清"场景是代码生成的，不能手拖" |
| 1:00–1:15 | **她试玩 + 列改动清单（§5）** | 自己摸游戏，写下 ≥5 条想改的东西 |
| 1:15–1:25 | 休息 | |
| 1:25–2:05 | **vibe coding：挑清单 + 接触屏输入（§6，40 分钟）** | 先挑 1 个清单里的小改动热身，再攻 TouchGestureInput |
| 2:05–2:35 | **构建 iPhone 版本（§7，30 分钟）** | 锁横屏 + 改 Player Settings → Xcode → 签名 → 装上她的手机 → 照单验证 |
| 2:35–2:45 | 收尾（§8） | 布置作业、预告 L3 |

超时优先级：§6 的 TouchGestureInput > §7 装机 > §5 改动清单 > §2 数据流讨论（讨论可挪到 L3 开头 10 分钟）。§7 卡在签名/证书上超过 15 分钟就先放弃，记下卡在哪一步，留到 L3 开头或额外约时间解决——**不要为了赶上 iPhone 演示压缩 §6**，触屏输入没写完，装上手机也玩不了，主次不能倒。

---

## 2. 上周作业答辩 + 数据流讨论（30 分钟）

### 2.1 代码答辩（15 分钟）

按 L1 §6.2 布置的作业验收：她讲一张 `results/plots/` 里的图、讲一个 `02_tag_correlation.py` 算出来的相关系数、回答"为什么生理特征都用相对基线而不用绝对值"（[[game-design-keep-simple-demos]] 之外的硬件设计原则，见 firmware/HARDWARE.md）。

提问角度（参考 [prompts.md](../experiment/analysis/prompts.md) P4）：
- 「你说难度和 GSR 正相关，除了紧张，还有哪三种解释？」——答不上来说明报告是抄 AI 结论没消化，回炉不是重做实验，是重新问 AI 追问一遍
- 「只采了 N 场，这个相关系数你自己信几成？」
- 场次不够 6 场或缺 rest 对照 → 记入待补清单，不卡今天进度，作业里继续补

### 2.2 讨论：怎样让数据流更清晰（15 分钟，只讨论不定案）

现状问题，投屏讲清楚，让她自己感受"数据对不上"的痛点：

- 她上周玩的是**她自己选的别的游戏**（节奏类/情绪起伏大），`record.py` 只在开头打了标签（难度、BPM、分数、失误……），生理数据和游戏内具体事件（哪一拍失误了）**没有精确到毫秒的对应关系**，只能整场对齐、靠回忆
- 标签是主观填的（1–5 分难度、分数是她记的），不是游戏自动导出的
- 今天做的这个节奏游戏，`JudgmentSystem` 其实每一次 Perfect/Good/OK/Miss 都算出了精确的时间点（相对歌曲的 `dspTime`），只是现在没有写日志——一旦写了，未来就能把"这一拍她 miss 了"和"这一刻 GSR 是不是真的在爬升"用**同一个时钟**对上，而不是像现在这样靠"整场事后回忆"

讨论问题抛给她（不定案，记下她的想法）：

1. 如果游戏能自己导出一份"每个音符判定结果 + 时间戳"的日志，你觉得该长什么样？（结构：`time, lane, type, judgment` 这种表格够不够？）
2. 这周作业要不要第一次尝试"同时"：戴着 ESP32、跑着 `record.py`，玩这个新做的节奏游戏（不用真正打通数据线，只是同一时间跑两个独立程序，之后手动对时间戳）？这是走向 S1 导论课讲的 S3 严谨实验（生理信号 ↔ 情绪/表现的精确映射）的第一小步
3. 现在游戏用鼠标模拟触屏，等真的能在手机上摸着玩了，"游戏内难度"和"生理反应"这条线才真正有意义——之前用别的游戏采集更多是练手，从这周起数据会越来越"能用于这个项目"

不需要今天定案，写进课后待办即可；如果她对①有具体想法，鼓励她课后带着这个想法去问 AI 该怎么实现（她的下一次 vibe coding 素材）。

---

## 3. 装机确认（10 分钟）

**串口/环境类问题不会出现在这堂课**（今天不碰 ESP32），只检查 Unity + Xcode + 仓库三样：

| 检查 | 怎么看 | 卡住先查 |
|---|---|---|
| Unity 打开工程能 Play | `music_project` → `Assets/_Game/Scenes/MainMenu.unity` → ▶️ | 版本装错（不是 6000.3.24f1）→ Hub 里重新 Install；卡在导入 → 等，首次导入较慢 |
| Xcode 装好 | 终端 `xcodebuild -version` 有输出 | 没装完额外组件 → 打开一次 Xcode App 让它跑完 |
| iOS 模块在 | Unity Hub → Installs → 找到 6000.3.24f1 → 点它旁边的齿轮 → Add modules，看 iOS Build Support 是否已勾 | 没装 → 现场装，边装边讲后面内容 |
| 仓库是最新的 | 终端里 `cd` 到仓库 → `git pull` | 冲突/权限问题现场处理 |

5 分钟内解决不了的环境问题先跳过，记下来，用 §6/§7 的等待时间（编译、下载）见缝插针修。

**额外一步（Unity 打开工程之后做）**：终端里跑 `unity mcp configure codex`，把 Unity 的 MCP 服务器接进她的 Codex——这样 §6 vibe coding 时 Codex 能直接操作打开的 Unity 编辑器（建物体、查场景树、跑 `RhythmGame → Build All Scenes`、读 Console），而不是只能改文件再等她手动切回 Unity 看效果。测试过这条链路是通的（Codex 官方支持 `unity mcp configure` 列出的客户端之一）。

---

## 4. Unity 基础界面导览（20 分钟）

投屏 Unity 编辑器，她的电脑跟着点。**只讲这个项目用得到的部分**，不做 Unity 通用教程式的大而全介绍。

| 面板 | 是什么 | 在这个项目里怎么用 |
|---|---|---|
| **Project 窗口**（左下） | 硬盘上 `Assets/` 文件夹的样子 | `Assets/_Game/Scripts` 全部代码、`Scenes` 场景、`Songs`/`Charts` 曲目和谱面、`Editor` 场景生成脚本 |
| **Hierarchy 窗口**（左上） | 当前打开场景里的所有物体（树状） | 打开 `Gameplay.unity` 看 `Conductor`、`NoteSpawner`、`Highway` 这些物体，对照 GAME_DESIGN.md §9 的场景结构图 |
| **Inspector 窗口**（右侧） | 选中一个物体后，它身上挂的组件和参数 | 点 `Conductor` 看 `leadTime`、`userOffset` 这些数字从哪来 |
| **Scene 视图 / Game 视图**（中间，切 Tab） | Scene = 上帝视角摆放场景；Game = 玩家实际看到的画面 | 平时看 Game 视图就够，Scene 视图很少用到 |
| **Console 窗口**（底部） | 报错、警告、`Debug.Log` 输出 | Codex 改完代码，这里出现红色就是编译错误——**复制完整一行**给 Codex，不要转述 |
| **▶️ Play 按钮**（顶部中间） | 运行游戏 | 按下去进入播放模式；再按一次退出。播放模式下**改的东西不会保存**，这是新手最容易踩的坑 |

**这个项目最特殊、必须讲清楚的一条规矩**（不讲她会以为 Codex 帮她改了却"没生效"）：

> 这个项目的场景**不是手工搭的，是代码生成的**。`Assets/_Game/Editor/` 下的脚本（比如 `GameplaySceneBuilder.cs`）负责"从头搭一遍场景"，菜单栏 **RhythmGame → Build All Scenes** 就是执行这些脚本。README 里写死了规矩："never hand-edit `Gameplay.unity` — change the builder and rebuild"。
>
> 所以：如果 Codex 改的是**纯逻辑/数值**的脚本（比如判定窗口的毫秒数、颜色常量），改完直接回 Unity 等它重新编译（左下角转圈），按 Play 就能看到效果。但如果改的是**场景该长什么样**（加一个新物体、改物体摆放），要先点一次 **RhythmGame → Build All Scenes**，再按 Play。**改完不确定要不要 rebuild，就问 Codex**："这个改动要不要重新 Build All Scenes？"

演示一遍：投屏点开 `Assets/_Game/Editor/GameplaySceneBuilder.cs` 看一眼（不用看懂），再点一次 RhythmGame 菜单让她知道这个入口在哪。

---

## 5. 她试玩 + 列改动清单（15 分钟）

只给她操作说明，不替她玩：

1. 按 Play，标题界面 → PLAY → Song Select 选一首歌 → 玩一遍（鼠标：点击=tap，点住=hold，点住快速划=flick，悬停在轨道里=drag）
2. 试一下 SETTINGS：调 Note speed、Audio offset，感受手感变化
3. 打开 CHART EDITOR 看一眼（不用真的做谱面，知道这功能在就行）
4. 打开 CHANGELOG.md 或 GAME_DESIGN.md §13 扫一眼已经做了哪些特效（连击变天空颜色、烟花、评级动画……），避免她想到的东西其实已经做了

**产出：她自己写下 ≥5 条"我想改的东西"**，鼓励覆盖不同类别（不是全都挑视觉，帮她想到这些维度）：

| 类别 | 例子 |
|---|---|
| 视觉 | 判定颜色、连击特效触发的数字、天空渐变的颜色 |
| 音效 | 换一个 tap 音效、连击到某个数加一层音乐 |
| 手感/难度 | 判定窗口宽一点/窄一点、默认下落速度 |
| 内容 | 加一首她喜欢的歌（用谱面编辑器，不用写代码）、加一句结算文案 |
| UI 文字/风格 | 标题、按钮文字、字体大小 |

这份清单是接下来 vibe coding 的原始素材，她拍板选哪几条先做。

---

## 6. vibe coding：挑清单 + 接上触屏输入（40 分钟）

### 6.1 热身：挑清单里 1 个纯改数值/颜色的小改动（10 分钟）

选一个**改完立刻能在 Play 模式看到效果**、风险最低的项，让她体会一次完整的 vibe coding 闭环。参考提示词（她自己组织语言，这只是骨架）：

```
我们在改 wearable_assisted_music_game 这个 Unity 项目。
我想把 Perfect 判定的效果颜色从青色换成【颜色】，这个颜色写在哪个脚本里？
帮我改掉，改完告诉我要不要在 Unity 里点 RhythmGame → Build All Scenes 才能看到效果，
还是切回 Unity 窗口等它编译完直接按 Play 就行。
```

流程：Codex 改代码 → 她切回 Unity（看左下角编译转圈）→ Console 有没有红字 → 按 Play 看效果 → 不对就把现象/截图描述给 Codex。改对了，第一次 commit，提交信息她自己写。

### 6.2 主线任务：给游戏接上触屏输入（25 分钟）

讲清楚为什么这是今天最重要的代码任务：GAME_DESIGN.md §8 定义了 `IGestureInput` 接口，现在只有 `MouseGestureInput`；今天要做的是照着它的样子，写一个 `TouchGestureInput`，这样装到 iPhone 上才能真正用手指玩，而不是"能装上但摸不动"。这正是 M4 里程碑写的东西，不是额外加的作业。

**教师先投屏带她读一遍** `MouseGestureInput` 的代码（不用她自己读完全部，重点看它实现了接口的哪几个方法：`Pressed`/`Released`/`Flicked`/`IsLaneHeld`/`IsPointerInLane`），再给她提示词骨架：

```
请先读 GAME_DESIGN.md 第 8 节「输入架构」，再打开 MouseGestureInput 这个类的完整代码给我讲一遍：
它怎么把鼠标事件变成 lane 编号、怎么判断 flick（快速划动）、IsLaneHeld 是怎么算的。

然后帮我写一个 TouchGestureInput，实现同一个 IGestureInput 接口，
用 Unity 新版 Input System 的 EnhancedTouch API（UnityEngine.InputSystem.EnhancedTouch），
每根手指按 touchId 单独记一份状态（因为触屏和鼠标不一样，可能同时按住不止一个轨道），
逻辑尽量照抄 MouseGestureInput 的判断方式（同样的 flick 速度阈值、同样的 lane 判定方式）。
写完之后：
1. 帮我改 Assets/_Game/Editor/GameplaySceneBuilder.cs 里创建 MouseInput 那几行（大约 89-96 行），
   照着旁边 AutoPlayInput"先建好物体，按需启用"的写法，
   在编辑器切到 iOS 平台时让 TouchGestureInput 变成传给 JudgmentSystem 和 HitFeedback 的 inputSource，
   Windows/Mac 平台还是用 MouseGestureInput，不要破坏现在能跑的部分。
2. 提醒我改完要不要点 RhythmGame → Build All Scenes。
写完解释你新写的每一段在干什么，以及为什么触屏要按 touchId 分开记录而鼠标不用。
```

跟着做（教师引导追问，不替她判断对不对）：
1. Codex 写完 `TouchGestureInput.cs` + 改完 `GameplaySceneBuilder.cs` → 回 Unity 看 Console 有没有报错 → 需要的话点 RhythmGame → Build All Scenes
2. Windows/Mac 上没有真手指——先不急着装手机测，打开 **Window → Device Simulator**（第一次用会提示装 `com.unity.device-simulator` 包，同意装）选一台 iPhone 机型，Play 模式下用鼠标在模拟器窗口里点/划，能模拟单指触摸，比每次都走一遍 Xcode 编译快得多；两根手指同时按（双轨 chord）目前编辑器里测不了，留到真机
3. 如果时间还够，可以让 Codex 顺手写一两个 EditMode 测试（`unity-cli` 的 `unity test` 命令，仓库里的 Tests 目录已经有判定窗口的测试例子可以模仿），验证不了触屏手感、至少验证逻辑没有明显 bug
4. 写不完是**预期内的**：能跑通"读接口 → 写实现 → 接好线 → 编译过 → Device Simulator 里单指能碰"就算今天达标，双指 chord 和手感调优（灵敏度、误触）留到 §8 作业

Commit：这是今天最重要的一次提交，提交信息她自己写清楚"接了触屏输入 + 平台切换逻辑，Device Simulator 单指验证过，真机/双指还没试"这类说明。

---

## 7. 构建 iPhone 版本（30 分钟）

**目标不是"游戏在她手机上完美可玩"，是"打通从 Unity 到她 iPhone 桌面的整条工具链，并且验证触屏真的接上了"**——这是第一次做，中间任何一步第一次踩坑都正常。

### 7.1 切换平台 + 改必要的 Player Settings（10 分钟）

1. File → Build Settings → 选 iOS → **Switch Platform**（第一次切换要重新处理所有贴图，会等一会儿，可以边等边讲下一步）
2. **锁定横屏方向**（Edit → Project Settings → Player → Resolution and Presentation → Orientation）：工程现在是 Unity 新建项目没人动过的默认值——**Auto Rotation，四个方向全允许**。改成 **Landscape Left**（固定单一方向，不要 Auto Rotation），其余三个勾选框会自动消失。这一步不是可选项：游戏的 highway 版面是按横屏画的，不锁的话真机上转一下手机整个画面就会歪
3. Player Settings → Other Settings 下确认（不确定的就问 Codex"这几项现在是什么值，帮我看一下对不对"）：
   - **Bundle Identifier** 改成她自己的反域名格式，比如 `com.<她的名字拼音>.rhythmgame`（Apple 要求全局唯一，免费 Apple ID 测试阶段要求不严但养成习惯）
   - **Target Device** 选 iPhone（不用勾 iPad，还没为平板版面测试过）
   - **Scripting Backend** 应该已经是 IL2CPP（iOS 平台只能用这个，一般是灰的选不了，选得了别的就是不对）
   - Signing Team 留空，交给 Xcode 那边选（下一步）
4. （有时间再做，不是今天的阻塞项）在某个启动早的脚本（比如 `Conductor` 或 `MainMenu` 的 `Awake`）里加一行 `Application.targetFrameRate = 60;` 和 `QualitySettings.vSyncCount = 0;`——避免手机默认帧率比想象中低，判定计时本身不受帧率影响（用的是 `dspTime`），但画面流畅度会受影响

### 7.2 Build → Xcode → 签名 → 装机（20 分钟）

5. **Build**：File → Build Settings → Build，选一个空文件夹（比如仓库外的 `~/Desktop/ios_build/`，**不要选在 git 仓库里面**），生成一个 Xcode 工程
6. **Xcode 打开**：在 Finder 里找到刚生成的文件夹，双击 `.xcodeproj` 用 Xcode 打开
7. **签名**：
   - 左侧选中项目 → TARGETS 选主 target → **Signing & Capabilities** 标签
   - 如果 Team 下拉里没有她的账号：Xcode 菜单 → Settings（旧版叫 Preferences）→ Accounts → 左下角 + → 用她的 Apple ID 登录（免费个人账号即可，不需要付费开发者账号）
   - Team 选她自己的名字（Personal Team）
8. **连手机、选设备**：数据线接好，Xcode 顶部设备下拉选到她的 iPhone 名字（如果没出现，回头检查 STUDENT_SETUP_MAC.md §6 的开发者模式/信任这台电脑是否做了）
9. **Product → Run**（或点左上角 ▶️）：Xcode 编译 + 装到手机上。**第一次 IL2CPP 编译比较慢，10–20 分钟是正常的，不是卡住**——先讲下一部分内容或提前收尾讨论，不用干等
10. **手机上第一次打开会被挡**："未受信任的开发者" → iPhone 设置 → 通用 → VPN 与设备管理 → 找到她 Apple ID 对应的开发者 App → 信任

**提前告诉她的免费账号限制**（管理期望，不是失败）：免费 Apple ID 签的 App 大概 7 天后会失效，需要重新用 Xcode 装一次才能继续用——这在个人测试阶段完全够用，正式发布才需要付费开发者账号，这个项目目前不需要。

卡在签名这步超过 15 分钟：先跳过，把报错截图存下来，留到 L3 开头或加时解决，不要占用后面收尾时间。

### 7.3 装上之后，逐项验证（不是"打开来看看"，是照单子测）

| 检查项 | 怎么测 | 没通过说明什么 |
|---|---|---|
| 横屏锁定生效 | 拿着手机转一圈 | 画面还是跟着转 → §7.1 第 2 步没生效，回去确认 Player Settings 存了 |
| 四条轨道都能点 | 依次点四条轨道的 tap 音符 | 只有部分轨道有反应 → TouchGestureInput 的 lane 判定逻辑有 bug |
| flick、hold 有反应 | 快速划一下、按住不放 | 讲清楚这两个手势具体触发条件不一样，分别测 |
| **两根手指同时按不同轨道** | 双指同时点两条轨道 | 这是 Device Simulator 测不出来、**只有真机才能验证**的东西——如果这里能行，说明 touchId 分开记录的逻辑是对的 |
| HUD 没被刘海/圆角挡住 | 看歌名、连击数、暂停按钮是不是被裁切 | 挡住了不是今天必须解决的问题，记下来，需要时再加 Safe Area 处理 |
| 音频偏移设置有意义 | 进 SETTINGS 调 Audio offset，感受手机喇叭和判定的错位感 | 手机喇叭延迟和 Windows 不一样，这个滑块就是为此存在的 |

前两项过不了就是今天要抓的真 bug；后面几项没做完属于正常的"留到作业"范围。

---

## 8. 收尾（10 分钟）

### 8.1 今天完成到哪一步，如实记录

在 CHANGELOG.md 的 `[Unreleased]` 里加一行她今天做了什么（哪怕是"TouchGestureInput 写了但没验证手感"），这是她这门课第一次往正式项目的 CHANGELOG 里写东西，讲清楚这个文件是干嘛的（给"以后的自己/别人"看项目发展到哪一步，不是随便记流水账）。

### 8.2 课后作业

1. **⭐ 触屏手感打磨**：如果 §6.2 没写完或没调好，继续跟 Codex 迭代 `TouchGestureInput`，装到手机上实测——每改一次都要重新走一遍 §7 的 Build → Xcode → Run（提示 Codex 帮忙确认有没有更快的迭代方式，比如 Xcode 里直接改完 Run 不用重新从 Unity Build，只要 C# 代码没变）
2. **⭐ 数据流实验**：按 §2.2 讨论的方向，这周至少采一场"同时跑 record.py + 玩这个节奏游戏"的数据，不用完美对齐时间戳，重点是感受"两条数据流分开跑"哪里别扭，带着具体感受来 L3
3. 清单里没做完的改动，选 1–2 条自己继续跟 Codex 做，git commit
4. 读 GAME_DESIGN.md §15 的 open questions（滚动速度固定/可调、Flick 要不要分方向），带自己的想法来 L3——这几条以后要接生理数据驱动难度，现在定形态

### 8.3 预告 L3

L3 继续磨 Demo 手感、根据这周数据流实验的体会调整实验设计的具体做法；教师课前拉她仓库看 commit 与 CHANGELOG，L3 开头 15 分钟答辩这周的改动。
