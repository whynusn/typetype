# ADR-444: “布局自己会说话”新主线——R4 第三遍收尾：组头刷新 / 详情按钮的键盘等价（行内快捷键 R / I）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库面板（`RepoEntriesPanel.qml`，载文中心「开源文库」tab）
> 前置：ADR-439（R4 第三遍交互收口；I5 当时明确“本遍不做，留待后续”）、ADR-443（源详情弹窗溢出修复）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

ADR-439 收口时，I5（组头刷新 / 详情按钮键盘够不到）是唯一留待后续的缺口：

| # | 缺口 | 证据 |
|---|---|---|
| I5 | 组头刷新 / 详情按钮（面板 delegate 内）键盘够不到 | delegate 内两个 `ToolButton`（`repoGroupRefresh` / `repoGroupInfoButton`）不在 Tab 链里；键盘用户可用头行「刷新全部」与 Enter 展开/载入走完主旅程，组级刷新/详情暂无键盘等价 |

ADR-439 当时不做的原因也写进了“不改什么”：delegate 内按钮进 Tab 链会打乱 H9 的“列表整体进出”Tab 模型，合适的等价键位需另立决策。本轮就是那个另立的决策：**不等价进 Tab 链，等价做行内快捷键**。

## 选项

| 方案 | 做法 | 否决 / 采纳理由 |
|---|---|---|
| A. 两个按钮进 Tab 链 | delegate 内 `ToolButton` 开 `activeFocusOnTab` | 否决：每行两个 Tab 停靠点，Tab 要在组数 ×2 个按钮上逐个走，打乱 H9 “列表整体进出”模型；虚拟化列表里 delegate 的 Tab 停靠还随滚动实例化/销毁，焦点去向不稳定 |
| B. 行内快捷键（采纳） | 列表持有键盘焦点时，`R` = 刷新当前行所属源，`I` = 打开当前行所属源的详情 | 采纳：零 Tab 链改动、零布局改动、零文案改动；与 ADR-439 的 Enter/Space 同款——列表本身就是键盘面，行内动作挂在行上 |
| C. 组合键（Ctrl+R / Ctrl+I） | 同 B，但要求修饰键 | 否决：单键更符合“少按多做事”；Ctrl 组合留给以后（例如全局刷新）；且 Ctrl+R 是浏览器式刷新心智，在本客户端无既有含义，占住它没有收益 |

## 决定

### A. 键位与语义

- `R`（Refresh）：刷新**当前行所属源**——与组头刷新按钮同一入口（`refreshSourceRequested(groupKey)`）+ 同一使能守卫（列表级加载中、该源正在刷新时不发请求，重复按 R 不重复刷新）。
- `I`（Info）：打开**当前行所属源的详情**——与组头详情按钮同一入口（`sourceInfoRequested(groupKey)`），无使能守卫（详情按钮本身常时可用）。
- 作用行：三种行（组头 / 条目 / 历史）都带 `rowGroupKey`，焦点落在哪一行都能对所属源操作，**不必先把焦点移到组头**——鼠标要 hover 到组头按钮才点得到，键盘反而少走一步。
- 生效范围：只在列表持有键盘焦点时生效——搜索框里敲字母不受影响（`Keys` 挂在 `groupList` 上，焦点在搜索框时事件不到这里）。
- 修饰键：只接无修饰键（Shift 除外：Shift+R 仍是 R）；Ctrl/Alt/Meta 组合不吞，留给以后。

### B. 不改什么

- Tab 链：H9 模型原样——搜索框 → 来源筛选 → 列表 →（列表整体进出）；两个组头按钮不进 Tab 链。
- 文案：本遍零文案改动——不在按钮旁、ToolTip 里、面板上补任何快捷键提示文字（R2：不补提示文字；快捷键只记在 ADR 与测试里，与 ADR-439 的 Enter/Space 同款处理）。
- 布局：不改分组、间距、尺寸；无新增可见元素。
- 功能逻辑：订阅/刷新/详情流程、模型行结构、后端一律不动；键盘路径只用既有信号（`refreshSourceRequested` / `sourceInfoRequested`）。
- 其余按键：Enter/Space/左/右/上/下接线原样（专用处理器先接，接了就不再进 `onPressed`，见“验证”）。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass3_group_shortcuts.py`（新，8 则）——R/I 接线、刷新守卫与按钮 `enabled` 绑定同款、详情无守卫、三行通用、Tab 链不动、修饰键守卫、零新增文案、无当前行时空操作；`ruff check` / `ruff format --check`（新测试文件）全过；`src/backend` 的 3 处 E402 为既有（本轮未动后端文件）。
- ui_probe：新 app 场景 `app-open-library-group-shortcuts.yaml` **19/19 步全过**——真实客户端、内置离线仓库（file://），不走网络：组头行按 `R` 后条目行出现「刚检查，内容无变化」（刷新成功的持久证据，见下）；组头行按 `I` 打开源详情弹窗，Esc 关窗；既有 app 场景 `app-open-library-keyboard` **47/47 步全过**，证明 `Keys.onPressed` 未吞 Enter/Space/方向键等专用按键。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr444.txt`）：**6231 passed / 3 failed / 0 errors**（274.48s），与基线逐项比对，**新增失败 0**（见下“基线比对”）。
- 截图对照（`hidden_files/screenshots/adr444/`，after-only：第三遍不改文案，无删前删后对照）：
  - `group-refresh-checked.png`：组头行按 R 后，条目行右栏出现「刚检查，内容无变化」。
  - `group-info-dialog.png`：组头行按 I 后，源详情弹窗打开（组头行焦点环仍在位）。

### R 的持久证据：为什么按 R 后条目行会变

`checked_without_change` 是快照装饰（`ott_sdk/snapshot.py::decorate_snapshot`）：刷新重查内容未变时保留原 `captured_at`、只推进 `last_checked_at`；`checked >= captured + 1.0` 即为真，条目行右栏显示「刚检查，内容无变化」（`RepoEntriesPanel.qml` 条目行元信息）。首次物化时 `checked == captured`，后缀不出现；所以“按 R 前无后缀、按 R 后有后缀”是刷新真实发生的持久证据，不依赖转圈那一瞬的时序。场景里先断言后缀不存在、再按 R、再轮询到后缀出现（10s 超时）。

过程问题（已修）：首版场景两处失败——(1) R 后 10s 等不到后缀：按 R 距物化不到 1s，刷新重查后 `checked < captured + 1.0`，后缀永不出现（刷新已完成，不会再变）；修法是按 R 前沉淀 2s（`probe_adr444_keys.py` 核实：直接调函数与真实按键都发射信号、后缀出现）。(2) I 后断言 `sourceInfoDialog` 对象找不到：对话框对象挂在 QQuickWindow 下、不在 contentItem 树里（AGENTS.md 已记陷阱），修法是定位弹窗内容按钮 `sourceInfoRefreshButton`（可见即打开、不存在即已关），与 ADR-439 的对话框断言同款。另：首版场景在 `NO_PROXY` 含括号 IPv6 的环境变量下装配失败（`httpx.InvalidURL: Invalid port: ':1]'`——`UpdateChecker` 构造 `httpx.Client` 时解析 `NO_PROXY` 里的 `[fd8b:...]` 报错；ADR-437 轮“去代理重跑仍失败”就是只清了 `http_proxy` 等、漏了 `no_proxy`/`NO_PROXY`）；本轮起 app 场景与全量运行的调用环境须连 `no_proxy`/`NO_PROXY` 一起清掉，根因在环境变量不在产品代码，不改产品。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr444.txt`）：**6231 passed / 3 failed / 0 errors**（274.48s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - passed 由 ADR-443 轮 6223 增至 6231，+8：全部为本轮新增测试（`test_qml_no_labels_pass3_group_shortcuts.py`）。
  - 3 个失败节点全部在基线内：`test_app_run.py::test_real_client_boots_without_qml_errors`、`test_scenario.py::test_every_scenario_passes` 与 `test_scenarios_are_free_of_qml_noise`。后两者所列问题步全部是既有场景的既有模式（旧式信号处理器警告、`app-open-library-subscriptions` 的「不支持 tag 钉扎」定位失败、`app-profile-stats` 的「按月」越界点击）；本轮新场景 `app-open-library-group-shortcuts` 在套件内 19/19 步全过，其 warnings=11 与其余 app 场景同款（全是打开载文页即触发的 `TypingPage.qml` 旧式信号警告，与本轮改动无关）。
  - 基线中另 31 个节点本轮未复现——其中 `test_update_checker.py` 的 16 则与 5 个 ui_probe 节点是清掉 `no_proxy`/`NO_PROXY` 后环境恢复（见上“过程问题”），其余为环境抖动（与 ADR-437–443 轮相同的波动口径）。
- **结论：新增失败 0，可提交。**

## 后续

- I5 至此收口：ADR-439 的 I1–I5 全部闭环；开源文库四页 + 两下钻弹窗的 R4 三遍（ADR-437–444）全部完成。
- 下一轮：新方向待用户决定；或继续盘点客户端其余页面（设置页、打字页）的标语/提示文字——按设计规则落地顺序，需先盘点再走 R4 三遍，不直接动手删。
