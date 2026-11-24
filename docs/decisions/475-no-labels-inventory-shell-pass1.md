# ADR-475: “布局自己会说话”新主线——主壳（窗口 + 导航 + 全局通知）盘点 + R4 第一遍（功能确认）

<!-- 状态: accepted | 决策日期: 2026-11-25 | 最后验证: 2026-11-25 -->

> 日期：2026-11-25 ｜ 状态：已接受 ｜ 范围：typetype 客户端主壳（`src/qml/Main.qml` + `src/qml/shell/` + 通知基础设施 `src/qml/managers/AppNotificationManager.qml`、`src/qml/components/AppNotification.qml`）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 结论不推翻；ADR-437–474（开源文库四页 + 两下钻弹窗、设置页 / 打字页、导入文本页 / 薄弱字页、载文中心、趋势图、个人中心页的 R4 三遍与后续收口）已全部收口。

## 背景

六个页面（开源文库、设置、打字、导入文本、薄弱字、个人中心）的新主线 R4 三遍已全部收口，个人中心页是 ADR-473 盘点时“客户端最后一块未盘点的页面”。页面之外还剩一块未盘点的常驻表面：**主壳**——窗口本身、五项导航、全局通知（更新提示是主壳唯一的自发文案）。ADR-473 曾把主壳排除在个人中心页盘点之外（“Main.qml 导航壳（页面标题即导航项）”），本轮把它补上；补完之后，客户端全部常驻 UI 表面均已进过新主线盘点。

本轮是主壳新主线的第一步：**盘点 + R4 第一遍（功能确认）**。只做两件事：

1. 逐条盘点主壳全部常驻文字，给出每条的处置（见下表）；
2. 确认主壳的功能与三种状态现状无缺口——新测试 `tests/test_qml_no_labels_pass1_inventory_shell.py` 以状态断言（不断言文案）锁死主壳的状态机，并把 verdict 为“改布局表达”的 1 条原文钉住（before-state pin），第二遍改布局时把 pin 从“在位”翻成“已删”，不许静默漏删或误删。

本轮**不动任何 UI、不动任何交互**。无界面变化，故无截图；第二遍按 R5 附删前删后截图对照，before 图在第二遍开始时现取。

## 盘点方法

- 逐文件提取全部 `qsTr` / `text:` / `title:` 字符串（行号以本轮核对的 HEAD d9aa6a6 为准），逐条读上下文；原始提取见 `~/workspace/goals/typetype-ott/hidden_files/adr475_raw_strings.txt`（11 行）。
- 分类按 R2：标语 / 提示文字 / 次要标签；内容本身（数据、状态词、动作按钮、控件选项）不在三类之内，默认保留。
- 例外按 R2：用户必须立刻行动的错误、不可逆确认、法律与许可信息，先问布局能不能顶上，顶不上就改表达方式、不硬删。
- 范围：`src/qml/Main.qml`（41 行）+ `src/qml/shell/MainNavigation.qml`、`MainGlobalNotifier.qml` + 通知基础设施 `src/qml/managers/AppNotificationManager.qml`（88 行）、`src/qml/components/AppNotification.qml`（53 行）。后两者本身无常驻文案（标题 / 正文全由调用方传入，是数据槽位不是文字），纳入范围只为确认更新提示的动作按钮机制与通知队列现状是否撑得住 S7 的改布局表达。
- 不在本轮范围内：六个页面及各自组件（ADR-437–474 已覆盖）；共享组件 `EmptyState.qml`、`SettingSectionHeader.qml`（无自有文案，文字由调用方传入，各页盘点已覆盖调用点的文案）。

## 盘点表

verdict 含义：**删** = 第二遍直接去掉该文字，布局承接其信息；**改布局表达** = 第二遍删文字、改分组/顺序/字号/间距承接其信息；**例外保留** = R2 例外，保留（第二遍可改表达方式）；**保留** = 内容本身，不在三类文字内。

### S. 主壳（Main.qml + shell/ + 通知基础设施）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| S0 | 窗口标题兜底 `"TypeType"`（`appBridge.windowTitle` 为空时） | 内容（应用名） | 保留 | 应用名本身；正常由桥接下发窗口标题 |
| S1 | 导航标题「跟打」 | 内容（页面名） | 保留 | 导航锚点；图标（键盘）+ `Position.Top` 分组已自明其为主功能 |
| S2 | 导航标题「载文」 | 内容（页面名） | 保留 | 导航�点；图标（文档）+ `Position.None` |
| S3 | 导航标题「薄弱字」 | 内容（页面名） | 保留 | 导航锚点；图标（引文）+ `Position.None` |
| S4 | 导航标题「个人中心」 | 内容（页面名） | 保留 | 导航锚点；图标（人像）+ `Position.Bottom`（元页面分组） |
| S5 | 导航标题「设置」 | 内容（页面名） | 保留 | 导航锚点；图标（齿轮）+ `Position.Bottom`（元页面分组） |
| S6 | 更新通知标题「发现新版本」 | 内容（事件本身） | 保留 | 通知的标题就是事件本身；`Severity.Info` + 顶部居中 InfoBar 已自明 |
| S7 | 更新通知正文「v%1 可用，前往「设置 → 关于与更新」下载安装」 | 提示文字 | 改布局表达 | 后半句「，前往「设置 → 关于与更新」下载安装」是寻路提示文字，不是内容；第二遍正文缩为「v%1 可用」，加动作按钮「去更新」（ADR-426 的 `actions` + `onAction` 机制已有，「去确认信任」同款），点击推设置页。导航跳转已有现成模式：`InstantSourcePanel.qml:77` 的 `Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))` |

主壳小结：**删 0 + 改布局表达 1（S7）= 1 条**为第二遍工作量；例外保留 0 条。主壳是客户端盘点下来文字最干净的表面——除更新通知正文里的寻路提示外，其余文字全是内容本身；五项导航的分组（Top 1 / None 2 / Bottom 2）与图标已按 R1 在表达层级。

## 功能确认（R4 第一遍）

主壳功能与三种状态现状无缺口，结论来自新测试的静态断言 + 既有测试套件（`tests/test_qml_main_shell.py`、`tests/test_qml_pages.py` 与 ui_probe 冒烟 / 真机 / 场景，全量轮内同跑）：

**窗口与导航**
- 窗口 1024×780、最小 800×520；标题由桥接下发（`appBridge.windowTitle`），桥接为空时兜底 `"TypeType"`；初始页 `defaultPage` 为 `TypingPage.qml`。
- 导航五项：标题 / 页面 / 图标 / 位置整体在 `MainNavigation`（`QtObject` 纯数据定义，不持有窗口状态、不直引 `appBridge`）；页面 URL 用 `Qt.resolvedUrl("../pages/...")` 解析，与原 Main.qml 的 `"pages/..."` 解析后为同一绝对 URL，共用 NavigationView 单实例缓存（`test_qml_main_shell.py` 已锁）。
- 分组：`Position.Top` 1 项（跟打）、`Position.None` 2 项（载文、薄弱字）、`Position.Bottom` 2 项（个人中心、设置），位置分组即层级表达。

**窗口失活暂停**
- `Main.qml` 的 `onActiveChanged`：窗口失活（`!active`）且桥接非空时调 `appBridge.pauseTypingFromWindowDeactivate()`；激活时不做任何事（恢复由打字页自己接管）。

**全局通知与更新提示**
- 管理器锚定：顶部居中、上边距 12、宽 `min(parent.width - 48, 420)`、`z: 999`；`Main.qml` 以 `anchors.fill: parent` 实例化通知组件，相对窗口的几何与原来一致；`appNotificationManager` 别名经两级链到管理器实例，各页调用不变。
- 队列：`maxVisible: 3`，超出进 `pending` 队列；一条通知销毁时取下一条顶上（`shift`），无丢失、无无限堆叠。
- 更新提示：`Connections` 由 `enabled: appBridge !== null` 门控；只在 `available && version` 时弹 `Severity.Info` 通知，停留 6000ms；`error` 参数本路径忽略——检查失败不在主壳弹通知，错误归属设置页（见下）。
- 动作按钮机制（S7 第二遍的承接点）：`AppNotificationManager.show()` 第 5 参 `options` 支持 `actions: [{id, label}]` + `onAction(id)` 回调（HCI H2，ADR-426）；`AppNotification` 把动作按钮渲染进 InfoBar 的 custom 行，点某动作发 `actionTriggered(actionId)` 并关闭本通知；无 actions 时不渲染按钮，行为与旧版一致。
- 复制：通知项 `showCopy: true`、`copyText: root.text`，InfoBar 原生复制按钮可用（内容类通知可复制正文）。

**三种状态**
- 加载态：**无显式加载态**（现状，非缺口）。主壳是静态 chrome（窗口 + 导航 + 通知槽位），无异步取数；各页自己的加载态由各页拥有。新测试锁死该现状——主壳五文件无 `BusyIndicator` / `ProgressBar` / `isLoading`。
- 空态：**无空态**（现状，非缺口）。导航五项恒在、通知按需出现，无“空列表”概念。
- 错态：更新检查失败在主壳**静默**（现状，非缺口，有归属）。失败反馈归属设置页 `UpdateSection`：`updateErrorText` 置错误文案（`UpdateSection.qml:23`），错误行在检查行下方展示（`:213–215`），状态行在失败时显示「检查更新失败」（`:106–110`），`onUpdateCheckFinished` 遇 `error` 置文案、成功时清掉（`:227–239`），且失败后不误显示「已是最新版本」（`:239` 注释）。主壳不重复弹失败通知，避免一次失败两处喊。

**键盘**
- 主壳五文件均无 `focusPolicy`：`MainNavigation` 是 `QtObject`（无焦点概念），`MainGlobalNotifier` 是裸 `Item`（无可聚焦子项），`Main.qml` 是 `FluentWindow`（焦点在 NavigationView 与各页内）；导航项的键盘可达由 RinUI `NavigationView` 框架提供，主壳代码无自定义焦点链。新测试锁死“五文件无 focusPolicy”现状；第二遍加动作按钮时须复核通知内按钮的 Tab 可达（第三遍）。

**附带确认（不改代码，只记结论）**
- S7 改布局表达的第二遍实现约束（已核实，不留到第二遍再发现）：`onAction` 回调**不得**写在 `MainGlobalNotifier` 的 `Connections` 处理函数里——`Connections` 不是 `Item`，词法作用域里没有 `Window` 附加属性（AGENTS.md 陷阱，`test_qml_main_shell.py` 锁死通知组件内无 `Window.window`）；回调须定义在通知组件根 `Item` 上（`Window.window` 在 Item 作用域可解析），再经 `show()` 的 `options.onAction` 传入；跳转走 `InstantSourcePanel.qml:77` 同款 `Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))`。
- S7 加动作按钮后 6000ms 是否够点：第二遍复核时决定（保留 6000 或随动作存在延长），本轮不定。
- 通知标题 S6 与正文 S7 的关系：标题是事件、正文是版本 + 寻路；第二遍正文缩短后标题仍须保留（无标题的 InfoBar 只剩版本号，事件本身丢了）。

## 决定

1. **盘点表即第二遍的工作清单**：1 条改布局表达（S7）按表执行，第二遍在测试 pin 里从“在位”翻成“已删”，同时断言新短正文 + 动作按钮在位；例外保留 0 条。
2. **R4 第一遍只确认功能**：本轮不改 QML、不改交互；新测试锁死主壳的状态机（窗口 / 导航分组 / 失活暂停 / 通知队列与更新守卫 / 无加载态 / 无 focusPolicy）与盘点 pin，基线绿。
3. **第二遍（下一轮）**：按 R4 只动 UI——S7 正文缩为「v%1 可用」+ 动作按钮「去更新」（点后推设置页），每改一处更新测试 pin，附删前删后截图对照（before 图在第二遍开始时现取；更新提示须用假桥接信号触发，`onUpdateCheckFinished(true, "x.y.z", "")` 注入）；第三遍再做交互（通知内按钮的 Tab 可达、6000ms 够点与否的复核）。
4. **ARCHITECTURE.md 本轮不同步**：本轮只加 ADR 文档 + 索引行 + 静态测试文件，未改任何源码与目录结构；与 ADR-437/445/453/473 同款处理。
5. **主线收口口径**：本轮之后，客户端全部常驻 UI 表面（六页 + 主壳）均已进过新主线盘点；“布局自己会说话”在客户端的落地范围至此闭合，下一轮方向待用户定（方向提问 09:00 已发，用户截至本轮未回复，未重问）。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass1_inventory_shell.py`：**12 passed**（10 则状态机断言 + 1 则盘点 pin 在位 + pin 计数 1 则）。
- 相关套件：主壳既有测试（`test_qml_main_shell.py` + `test_qml_pages.py` + 新盘点测试）**26 passed**；ui_probe 全套 **23 passed**（244.89s）。
- `ruff check` 与 `ruff format --check`（新测试文件）全过（初版 1 处 format 漂移已归一）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：**6583 passed / 0 failed**（clean env，336.86s；上轮 6571/0；总数 6583 = 上轮 6571 + 本轮新增 12 则，12 则新测试全部通过）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr475.txt`）：**6583 passed / 0 failed**。基线 `fail_after.txt` 为空（ADR-466 刷新：旧基线 34 个节点已全部消除）；本轮 0 失败，新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限与遗留

- 本阶段无界面变化（QML 一字未动；无截图，第二遍附删前删后对照）。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问；主线在客户端的落地范围本轮闭合后，下一轮方向待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 主壳第二遍（ADR-476 候选，S7 改布局表达：正文缩为「v%1 可用」+ 「去更新」动作按钮）留待下一轮。
