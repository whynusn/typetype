# ADR-435: HCI H11——P2 polish 下（目标放大、加载骨架、状态展开、Toast 加去向）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库交互面（`RepoEntriesPanel.qml` + `HubRegistryDiscoveryDialog.qml` + `HubActionBar.qml` + `HubRightPanel.qml` + `HubMainLayout.qml` + `TextLoadHubPage.qml`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H11（S-10 另一半，修 H-16、H-20、H-21、H-23，P2）；用户 2026-11-16 确认按 H1–H11 顺序推进。
> 终点：H11 是 HCI 阶段的最后一站；H1–H11 至此全部落地（P0 3 条、P1 8 条、P2 13 条审计问题对应修复完成，见设计文档 §1 审计表与 §5 分阶段表）。

## 背景

P2 上半（H10）修完搜索清除、双击提示、订阅行可点、拒绝说明、刷新改名后，剩下四处小摩擦：组头/列表头的 28 px 按钮偏小（Fitts 定律：小目标难命中）、发现页加载时只有一行小字（用户分不清“正在加载”还是“页面空了”）、联邦载文时 Busy 只转圈不报已等多久（45 秒超时前用户不知道在等什么）、右栏状态文案单行截断（长错误看不全、想复制得手打）、添加订阅的成功 toast 只有 1.8 秒且不告诉用户去哪看结果。设计文档 S-10 把这批 polish 分两批做，H11 做下半（H-16、H-20、H-21、H-23）。

## 已核实（本轮实测与代码核对）

- **失败没有 toast，“失败 toast 同款”无处可改（H-23 的一半）**：订阅失败的反馈按 H1 设计走行内红字 + 「重试」（发现页 `discoverySubscribeError` + `discoverySubscribeRetryButton`、添加订阅对话框 `_dirSubErrors` 行内红字），全仓没有订阅失败 toast。设计文档 S-10 的 H-23 原文“失败 toast（S-01）同款”——S-01 的失败路径本身就没有 toast，故本阶段只统一两路成功 toast，不新造一个失败 toast；失败行内文案本身已带下一步（“请检查网络后点「重试」”），去向不缺。
- **发现页成功 toast 早已是 4 秒 + 去向文案（H1/H2 已落地）**：`TextLoadHubPage.qml` 发现页路径是 `notifySubscriptionAdded(url, name, "已订阅%1，正在拉取文本，稍后在开源文库列表里出现", 4000)`；本阶段只补添加订阅路径（原 1800 ms + 短文案“订阅添加成功”），两路至此统一。pending 订阅仍走 `notifySubscriptionAdded` 内的信任引导分流（H2），不走普通成功文案。
- **RinUI Dialog 的内容在对象树里出现 3 份（场景写作教训）**：快照证实 `HubRegistryDiscoveryDialog` 的内容在对象树里有 3 个副本（popup 内一份 + 两个布局容器），`count` 断言会对骨架灰条数出 9 而不是 3。故组件场景不数对话框内的条目个数，改取第 3 根灰条证明 3 根在位；根数本身由静态契约测试锁死（`Repeater model: 3`）。AGENTS.md 已记此陷阱。
- **对话框对象挂在 QQuickWindow 下，不在 contentItem 树里（截图流程中核实）**：真机离屏下 `Driver.find` 从 `window.contentItem()` 出发，定位不到闭合对话框的对象本身（只能定位到其内容）；H10 的对话框截图走真实点击链开窗后定位内容。H11 的骨架截图同款做法：点击链打开发现页后，用 `QObject.findChildren("discoveryDialog")` 直接取对话框对象置 `_loading` 定格加载态。另：打开后沙箱无网，注册表拉取必失败，失败回包会把 `_loading` 打回 false 并写 `_error`——须先等失败文案出现（拉取已结束，不会再翻转），再同时置 `_loading=true`、清 `_error`，只留骨架；否则抓到的是失败态而非骨架。AGENTS.md 已记此陷阱。
- **本地文库「导入文本」按钮不在 H-16 范围内**：设计文档 S-10 的 H-16 针对开源文库组头/列表头；本地/练单器共用 `TextSourceListPanel` 头部插槽，其 28 px「导入文本」按钮改动会牵连本地文库，留待后续阶段评估，本阶段不动；静态测试锁死它仍为 28 px（防顺手改）。
- **联邦载文「已等 N 秒」截不到进行态**：file:// 内置源载文瞬间完成，Busy 出现不到 1 秒，截图与场景都抓不到进行态；计时逻辑（1 秒 Timer、结束清零）由静态契约测试锁死，场景只断言初始隐藏。
- **骨架不能用 Repeater（H5 断言）**：骨架初版用 `Repeater { model: 3 }` 生成三根灰条，全量测试报 `test_discovery_findable_h5` 新增失败——该测试锁死发现页对话框内不得出现 `Repeater`（H5「Repeater 换 ListView」的回归锚）。骨架改三根显式 `Rectangle`（不等长右 margin 0/48/96），不弱化 H5 断言。
- **页面行预算 651 → 661**：`TextLoadHubPage.qml` 因 H11 的复制信号接线（+6 行）与 toast 统一注释（+4 行）涨到 661 行，触发 `test_page_line_budgets`。按该测试的既定口径（H6 曾 650 → 651），在 ADR 说明并调预算——新增的只是信号接线与注释，无布局本体写回页面。

## 决定

1. **目标放大（H-16）**：开源文库列表头「刷新全部源」按钮、组头刷新按钮、组头详情按钮一律 28 → 32 px（RinUI Button 下限）；组头高 38 → 40 px（副行版 46 → 48 px，保持 8 px 差），表头行高 28 → 32 px 容纳按钮；间距保持 8 px。本地文库「导入文本」按钮不动（见上）。
2. **加载骨架（H-20）**：发现页加载态从一行小字改为 3 行灰条占位（不等长，像列表行的标题 + 副行）+ 「正在加载注册表…」；联邦载文 Busy 旁加「已等 N 秒」（1 秒 Timer 只在 `federatedContentLoading` 为真时走，结束清零归位，不留陈旧秒数）。
3. **状态展开（H-21）**：右栏状态文案从单行截断改为最多 2 行（`wrapMode: Text.Wrap` + `maximumLineCount: 2`，固定高 24 px 随之取消）；超长截断时悬停提示看全文（`Text.truncated` 判定，只在被截断时弹）；错误文案旁加「复制」按钮（只在有错误时出现，平时不占位），经信号链 `HubActionBar.copyStatusRequested` → `HubRightPanel` → `HubMainLayout` → 页面调 `appBridge.copyToClipboard`（组件不直引桥接，`TextInfoCard` 同款）。ToolTip 挂在 Text 本身、可见条件走 `HoverHandler`（AGENTS.md 陷阱：挂 MouseArea 下会吞点击）。
4. **Toast 加去向（H-23）**：添加订阅的成功 toast 改为 4 秒 + 「订阅添加成功，正在拉取文本，稍后在开源文库列表里出现」，与发现页同款；`statusMessage` 仍留短句「订阅添加成功」。失败 toast 无（见上“已核实”），不新造。
5. **页面行预算 651 → 661**：见上“已核实”——复制信号接线与 toast 统一注释让 `TextLoadHubPage.qml` 涨到 661 行，预算随之调整；无布局本体写回页面。

## 不改什么

- 信任模型、许可白名单、订阅协议与后端：均不动；本阶段不新增任何后端 Slot。
- `OpenLibraryListModel` 行结构与后端：零改动；H9 的 Tab 链与键盘操作不变；鼠标交互全部保留。
- 搜索去抖（200 ms）、双击载入、H10 的五项 polish：均不动。

## 验证

- 静态契约测试 `tests/test_qml_hci_h11_polish.py`：8 passed（目标尺寸与组头高、本地按钮作用域、骨架结构、等秒计时、状态两行与悬停全文、复制按钮与信号链、两路 toast 统一 4 秒 + 去向）。
- 交互场景 `tools/ui_probe/scenarios/component_discovery_loading_skeleton.yaml`：8/8 全过（0 错误，0 警告，0 绑定环）——注入 1 个 hub → 骨架第 3 根灰条在位 → 置 `_loading` 真 → 骨架仍在 → 全程无新增 QML 噪声。
- 交互场景 `tools/ui_probe/scenarios/app_open_library_h11_polish.yaml`：10/10 全过（0 错误，10 警告全为既有旧式信号处理器警告，0 绑定环）——列表头刷新按钮 32 px、组头高 40 px、组头刷新与详情按钮 32 px、状态文案 `maximumLineCount` 2、无错误时复制按钮隐藏、未载文时等秒文案隐藏。本场景省略最终的 `no_new_messages` 断言（H10 场景同款省略；H11 自身的无新增噪声由组件场景覆盖）。
- 真机截图（`hidden_files/screenshots/h11/`，离屏，零网络）：三张——`h11-targets-32px.png`（开源文库列表，组头 40 px、列表头与组头按钮 32 px）、`h11-status-two-lines.png`（1000 px 窄窗下长错误文案折两行 + 右侧「复制」按钮；文案取应用内真实的 45 秒超时句）、`h11-discovery-skeleton.png`（发现页对话框，3 根不等长灰条 + 「正在加载注册表…」；裁切放大核实 3 根在位）。联邦「已等 N 秒」不出图（见上“已核实”）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，`full_run_h11.txt`）：6122 passed / 26 failed / 3 errors，失败集 29 项逐项核对，**新增失败 0**（见下“基线比对”）；首轮曾报 4 项新增失败（见“基线比对”），均已修掉后重跑归零。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（均为旧文档缺状态标记，与 H11 无关）/ 0 错误，验证通过。

## 基线比对

- 本轮全量（`hidden_files/full_run_h11.txt`，第二轮）：6122 passed / 26 failed / 3 errors；失败集 29 项逐项核对——28 项逐字在 `fail_after.txt` 基线（34 项）之内；唯一字面差异是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 在基线里记为 ERROR、本轮为 FAILED，**是同一测试**（H10 轮 `full_run_h10b.txt` 里同样为 FAILED），失败原因同为 app 模式场景在 bootstrap 期撞上本机 `NO_PROXY` 含 `[::1]` 等带方括号 IPv6 字面量、httpx 解析代理绕行规则抛 `InvalidURL`（`UpdateChecker.__init__` 建 `httpx.Client()` 时触发，与 H11 改动无关；基线里 `test_update_checker.py` 的失败同源）。16 个 app 模式场景全部同一原因装配失败；组件场景（含 H11 新增的骨架场景）在全量内通过。新增失败 0。
- 基线内本轮通过的 5 项：`tests/ui_probe/test_isolation.py::test_app_scenarios_are_sandboxed`、`test_scenario_subprocess_env_is_sandboxed`、`tests/ui_probe/test_qml_smoke.py::test_no_unexpected_warnings`、`tests/ui_probe/test_scenario.py::test_scenarios_are_free_of_qml_noise`、`test_scenario_engine_reports_failures_selfcheck`——均为 ui_probe 隔离/噪声类环境波动项；不改基线文件（基线是“至多这些失败”的允许集，通过项变多不构成回归）。（`test_every_scenario_passes` 在基线里记为 ERROR、本轮为 FAILED，是同一测试的状态变化，见上一条，不计入通过项。）
- 首轮全量（`full_run_h11.txt` 被第二轮覆盖前为 6118 passed / 30 failed / 3 errors）报 4 项新增失败，均已修后重跑归零：`test_status_text_logic`（状态文案显隐改挂 RowLayout，旧断言未同步）、`test_page_only_instantiates_and_wires_signals`（toast 改 4 秒 + 去向文案，旧断言 1800 未同步）、`test_discovery_findable_h5`（骨架初版用 Repeater，撞 H5 禁令——已改三根显式灰条，不弱化 H5 断言）、`test_page_line_budgets`（页面 661 行超 651 预算——已按既定口径在 ADR 说明并调预算至 661）。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H10 句后追加 H11 一句（P2 polish 下已落地）。
- `docs/decisions/README.md`：索引补 ADR-435 一行。
- `CHANGELOG.md`：[Unreleased] Added 补 H11 条目。
- HCI 阶段 H1–H11 至此全部完成；HCI 主线收口，下一方向由用户决定（设计文档 `hci-open-library-design.md` 的 24 条审计问题对应修复已全部落地）。
- 附录待核实项：RinUI `TextField` 清除能力（项 7）与下架原因字段（项 6）已在 H10 闭环；本轮新增两条实测结论见 AGENTS.md（Dialog 内容三副本、对话框对象挂在窗口下）。
