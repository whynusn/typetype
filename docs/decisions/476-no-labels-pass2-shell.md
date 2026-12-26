# ADR-476: “布局自己会说话”新主线——主壳 R4 第二遍（S7 更新通知正文缩短 + 「去更新」动作按钮）

<!-- 状态: accepted | 决策日期: 2026-11-25 | 最后验证: 2026-11-25 -->

> 日期：2026-11-25 ｜ 状态：已接受 ｜ 范围：typetype 客户端主壳（`src/qml/shell/MainGlobalNotifier.qml`，更新通知正文 + 动作按钮）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-475（主壳盘点 + R4 第一遍功能确认，S7  verdict 为“改布局表达”，本轮即该条的第二遍落地）；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 结论不推翻。

## 背景

ADR-475 盘点主壳全部常驻文字（11 行原始提取），只剩 1 条待改：**S7 更新通知正文「v%1 可用，前往「设置 → 关于与更新」下载安装」**——后半句「，前往「设置 → 关于与更新」下载安装」是寻路提示文字，不是内容本身。主壳其余文字全是内容（窗口标题兜底、五项导航标题、通知标题「发现新版本」），删 0、例外保留 0。

本轮是主壳新主线的第二步：**R4 第二遍（优化 UI）**。只动 UI：正文缩为「v%1 可用」，寻路信息改由动作按钮「去更新」承接（点击推设置页），每改一处更新测试 pin，附删前删后截图对照。交互层面的复核（通知内按钮的 Tab 可达、6000ms 够点与否）按 ADR-475 决定 3 留给第三遍，本轮不做。

## 决定

1. **正文缩为短句**：`qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version)` → `qsTr("v%1 可用").arg(version)`。标题「发现新版本」保留（无标题的 InfoBar 只剩版本号，事件本身丢了）。
2. **寻路改由动作按钮承接**：`show()` 第 5 参 options 传 `actions: [{id: "go-update", label: qsTr("去更新")}]` + `onAction: root._onUpdateAction`（ADR-426 的 `actions` + `onAction` 机制已有，「去确认信任」同款；无 actions 时行为与旧版一致，`AppNotification` 不渲染按钮）。
3. **回调定义在根 Item 上**：`_onUpdateAction(actionId)` 定义在 `MainGlobalNotifier` 根 `Item` 上（`AppNotificationManager` 与 `Connections` 之前），只在 `actionId === "go-update"` 时经 `Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))` 推设置页（`InstantSourcePanel.qml:77` 同款跳转）。不得写进 `Connections` 处理函数里——`Connections` 不是 `Item`，词法作用域里没有 `Window` 附加属性（AGENTS.md 陷阱；ADR-475 已核实）。
4. **停留 6000ms 保留**：ADR-475 留待第二遍复核的“6000ms 是否够点”——本轮保留 6000。理由：动作按钮是现成的 InfoBar custom 行按钮（与「去确认信任」同款渲染），6 秒与信任引导 toast 的 4 秒相比已留有余量；是否延长属于交互节奏判断，随第三遍的 Tab 可达复核一并定，不在本轮 UI 改动里顺带改行为。
5. **其余接线一字不动**：守卫（`enabled: appBridge !== null`）、触发条件（`available && version`）、标题、管理器几何（顶部居中 / 上边距 12 / 宽 `min(parent.width - 48, 420)` / `z: 999`）、队列（`maxVisible: 3`）、复制按钮、检查失败在主壳静默（归属设置页 `UpdateSection` 错误行）全部保留。

## R1–R5 对照

- **R1 布局即说明**：通知从“标题 + 一行长正文”变成“标题 + 版本号 + 动作按钮”——事件（标题）、数据（版本号）、动作（按钮）三者各就其位：版本号是内容，按钮是动作，寻路不再用一句话教用户走。
- **R2 砍掉提示文字**：删的是后半句寻路提示，不是信息——去更新的路径由按钮本身承接（点按钮即到设置页，比“前往设置 → 关于与更新”少两步操作）。
- **R3 三重收益**：UX——通知变短、一眼看完，点按钮直达比按文字寻路更快；DX——复用 ADR-426 已有机制（`actions` + `onAction`），不新增组件、不改管理器与通知项；AX——按钮是真实可聚焦控件（第三遍验 Tab 可达），比纯文字提示对键盘与读屏用户更友好。硬约束：功能、加载/空/错三态、键盘可达性、全量测试基线全部保持（见验证）。
- **R4 三遍工作法**：本轮只做第二遍（UI）；第一遍（ADR-475 功能确认）与第三遍（交互复核，ADR-477 候选）各独立提交、可独立验证。
- **R5 验收**：布局自明（删后截图：标题 + 版本号 + 按钮，一行看清）+ 目标测试（断言状态与接线，不断言文案之外的东西）+ ui_probe 截图前后对照（before/after 各 2 张 + 点击后设置页 1 张）。

## 评估标准对照

- **Nielsen 十大启发式**：贴合系统与真实世界（按钮文案「去更新」即动作本身，不用学“设置 → 关于与更新”的寻路词）；用户控制与自由（通知可手动关闭、超时自关，按钮不强制）；一致性与标准（与「去确认信任」同款动作按钮机制）；错误预防（按钮只在 `go-update` 时跳转，非该 id 不做任何事，防未来多动作串扰）；识别优于回忆（按钮在位即入口，不用记住设置页里的区块位置）。
- **Fitts 定律**：按钮在通知内，与正文同行、位于关闭按钮左侧，目标大、距离短；比“读完寻路文字 → 关通知 → 点导航设置 → 找关于与更新”四步的目标总距离短得多。
- **Hick 定律**：通知内从“一段话（含一个隐含动作）”变为“一个按钮”，选择从解析句子降为点一个目标。
- **加载/空/错三态**：主壳无加载态、无空态（ADR-475 已锁死现状）；错态仍归属设置页 `UpdateSection` 错误行，主壳不重复弹失败通知——本轮一字未动。
- **键盘可达性**：本轮只改 UI，按钮的 Tab 可达留待第三遍实测复核（ADR-477 候选）；静态上按钮是 RinUI `Button`（`AppNotification` 的 `Repeater` 内，`objectName: "notificationActionButton"`），与「去确认信任」同款可聚焦控件。
- **中文文案清晰度**：正文只剩版本号（数据本身）；按钮「去更新」是动作本身，无行话、无寻路词。

## 改动清单

| 文件 | 改动 |
|---|---|
| `src/qml/shell/MainGlobalNotifier.qml` | 正文缩为 `qsTr("v%1 可用").arg(version)`；`show()` 加第 5 参（`go-update` / 「去更新」/ `onAction: root._onUpdateAction`）；根 Item 新增 `_onUpdateAction` 回调（`go-update` 时推设置页）；文件头注释同步（文案不再“与原内联一致”） |
| `tests/test_qml_no_labels_pass1_inventory_shell.py` | pin 翻面：`INVENTORY_PINS` → `INVENTORY_REMOVED_PINS`，`test_inventory_pin_present` → `test_inventory_pin_removed`（断言旧全句不在代码里）；`test_notifier_update_guard_and_duration` 同步新短正文 + 动作接线；`test_notifier_no_window_reference_in_connections` 改为只查 Connections 块内无 `Window.window`（根回调用 `Window.window` 推设置页是合法的） |
| `tests/test_qml_main_shell.py` | `test_notifier_holds_manager_and_update_wiring` 同步：新短正文 + 动作接线 + 旧全句不在位 + `Window.window` 只查 Connections 块内 |
| `tests/test_adr476_shell_update_action.py`（新） | S7 动作契约 4 则：短正文替换（旧寻路片段全无残留）/ show() options 接线 / 回调定义在根 Item 上不在 Connections 内 / 回调只在 `go-update` 时推设置页（与导航定义同款 URL） |
| `docs/decisions/476-no-labels-pass2-shell.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引 |

## 验证

- 目标测试：`tests/test_adr476_shell_update_action.py`（4 则）+ 盘点测试（12 则）+ 主壳测试（`test_qml_main_shell.py`，4 则与本轮相关）= **20 passed**；相关套件（+ `test_qml_pages.py` + `test_qml_settings_update_section.py`）**34 passed**。
- ui_probe 全套：**23 passed**（253.48s）。
- `ruff check` 与 `ruff format --check`（3 个改动测试文件）全过；全仓 `ruff check` 全过、`ruff format --check` 733 文件已格式化。
- docs 校验：`scripts/verify-framework.sh` **13 通过 / 14 警告 / 0 错误**（与基线数一致）。
- 全量测试：**6587 passed / 0 failed**（clean env，358.89s；上轮 6583/0；总数 6587 = 上轮 6583 + 本轮新增 4 则，4 则新测试全部通过）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr476.txt`）：**6587 passed / 0 failed**。基线 `fail_after.txt` 为空（ADR-466 刷新：旧基线 34 个节点已全部消除）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- `hidden_files/screenshots/adr476/`（脚本 `capture_adr476.py`；before 在改前 HEAD `fe696a6` 跑同一脚本，触发方式为桥接注入 `updateCheckFinished(True, "9.9.9", "")`，不走网络）：
  - before/after 各 2 张（全窗 + 以通知正文为锚的裁剪放大）：改前「发现新版本 / v9.9.9 可用，前往「设置 → 关于与更新」下载安装」；改后「发现新版本 v9.9.9 可用 ［去更新］」一行，标题 + 版本号 + 按钮，无重叠、无裁剪。
  - after 专有 1 张：点「去更新」后设置页，「关于与更新」区块滚入视野在位——按钮推设置页已真机验证。
  - 两版 QML 消息均为 0 条。
- 目视复核通过：信息没丢（事件、版本号、去更新的入口三者都在），通知更短；其余布局一致。

## 已知局限与遗留

- 第三遍（ADR-477 候选）：通知内「去更新」按钮的 Tab 可达实测 + 6000ms 够点与否的复核（保留或延长）。本轮只做第二遍（UI），按 R4 不越界。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问；主壳三遍收口后（第三遍 ADR-477），客户端六页 + 主壳的新主线 R4 三遍全部收口，下一轮方向仍待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 推送导出已刷新到 526fb27（batch1 1335 文件/15,703,322 B，batch2 274 文件/4,847,433 B，+2/−0），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。

## ARCHITECTURE.md 同步

- 本轮不同步：只改一处 QML 接线（正文 + 动作按钮），未新增/删除文件、未改目录结构；`ARCHITECTURE.md:675` 对 `MainGlobalNotifier.qml` 的描述是文件级（管理器实例 + 更新提示 Connections 迁入），不含通知正文细节。与 ADR-475 同款处理。
