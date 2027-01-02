# ADR-449: “布局自己会说话”新主线——R4 第三遍（打字页键盘导航收口）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端打字页（typing/）的键盘导航 + 载文中心本地列表
> 前置：ADR-437–448（R4 第一遍功能确认、第二遍 UI、第三遍交互 I1–I19 盘点）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

R4 第三遍（交互）的审计（`~/workspace/goals/typetype-ott/hidden_files/adr448_interaction_audit.md`，2026-11-23）盘点出 20 个交互缺口。ADR-448 收口了其中的 I1、I2、I7、I5、I9 与 S16。本轮收口审计建议的下一批 5 项——打字页键盘导航主题：I3（历史表）、I4（文本信息卡）、I11（文本列表面板）、I8（成绩 pill）、I18a（上 pane 只读区 Tab 停靠），全部是交互接线、不改文案与功能逻辑。

## 改动清单

### I3：历史表键盘可达（P1）

`HistoryArea.qml`：`TableView` 没有 `keyNavigationEnabled`（ListView 专属属性），焦点行由 `_currentRow` 自管：

- 表整体进 Tab 链（`activeFocusOnTab: true`，`objectName: "historyTableView"`）；获焦且 `_currentRow < 0` 时从首行起。
- 上下键移焦点行（越界守卫 + `positionViewAtRow(..., TableView.Visible)` 滚入视口）；Enter/Space/Ctrl+C 复制当前行成绩（与右键复制同一入口 `_copyRow(row)`，原内联复制逻辑抽进该函数，右键路径改调它）。
- 焦点环：delegate 边框只在 `row === root._currentRow && tableView.activeFocus` 时描 2px 主色（与斑马纹底色分离；TableView 每格都是一个 delegate，环按格描、整行看是行轮廓）。
- 鼠标点行同步键盘焦点行（ADR-439 同款）：`MouseArea` 增加 `Qt.LeftButton` 受理，左键点行置 `_currentRow` + `forceActiveFocus()`，点后方向键从该行继续走；右键复制不变。

### I4：文本信息卡键盘可展开（P1）

`TextInfoCard.qml`：此前展开 / 折叠是整卡 `MouseArea` 独占，键盘打不开卡片，也就够不到「复制预览」按钮。

- 卡片整体进 Tab 链（`activeFocusOnTab: true`，`objectName: "textInfoCard"`）；Enter/Space 与鼠标同入口 `_toggleExpanded()`（同守卫 `content.length > 0`）。
- 焦点环：卡根末尾加纯 Rectangle 覆盖层（2px 主色描边，`visible: root.activeFocus`，不拦截鼠标，ADR-439 同款）。
- 鼠标点卡同步焦点（`onClicked` 里 `root.forceActiveFocus()`），点后 Enter/Space 从当前展开态继续翻。

### I11：文本列表面板键盘可达（P1）

`TextSourceListPanel.qml`：

- 列表进 Tab 链（`keyNavigationEnabled: true`、`activeFocusOnTab: true`，ADR-439 同款）；获焦且 `currentIndex < 0` 时置 0；Enter/Space 选中当前行（`_selectCurrentRow()`，与鼠标点行同一入口 `itemClicked(originalIndex)`）；上下键留给 `keyNavigationEnabled`，不另接。
- 焦点环与选中态分离：delegate 加 `rowFocused`（`ListView.isCurrentItem && listView.activeFocus`），2px 主色描边只在列表获焦时显；选中态仍是 `highlighted` 底色。
- 搜索框 Down 进列表（此前搜索框 Tab 下来无路进列表）。
- 刷新按钮禁用时焦点回落：点下刷新即开始加载、按钮失能，焦点当场滑到页面根；下一帧若焦点仍无家可归（`_focusIsHomeless()`，ADR-448 I5 同款祖先链判定），回落到搜索框（不可搜索时回列表）。**加载结束不抢回焦点**：异步加载期间用户早已走开，与 ADR-448 I5 的瞬时失能不同，故不做 enable 回落（有意的偏离，见下“决定”）。
- 鼠标点行同步键盘焦点行（`listView.forceActiveFocus()`，ADR-439 同款）。

### I8：成绩区 6 个 pill 是纯展示（P1）

`ScoreArea.qml`：6 个 `PillButton` 是可勾选的 `RoundButton`（RinUI `PillButton.qml`：`highlighted: checked; checkable: true`），默认进 Tab 链，每次 Tab 白停 6 次，Space/Enter 还会翻转 `checked` → `highlighted` 高亮，无功能、无反馈、无恢复。改：6 个各加 `activeFocusOnTab: false` + `checkable: false`；`checked: true` 保留，外观不变（截图对照见下：前后成绩条无视觉变化）。

### I18a：上 pane 只读文本区不进 Tab 链（P2）

`UpperPane.qml`：上屏区是 `readOnly: true` 的 `TextArea`，仍占一个 Tab 停靠点：停在上面打字无事发生，Enter 还会冒泡到页面根 `Keys.onPressed` → `TypingShortcuts.handleKeyPress` 触发暂停（误触）。改：`activeFocusOnTab: false`（只读展示不进 Tab 链）。鼠标点选文本仍可聚焦（`activeFocusOnTab` 只去 Tab 停靠，不禁点击获焦）；Enter 冒泡行为本身是页面设计（输入区 Enter 同样触发暂停），不在此改。I18(b) 拖动柄键盘等价留待后续轮次。

## 附带改动（场景可定位性）

- 给场景要定位的控件加 `objectName`（ADR-439 同款）：`historyArea`（HistoryArea 根）、`historyTableView`、`textInfoCard`、`listPanelRow`（列表行 delegate）。`objectName` 不影响渲染与布局。

## 决定

1. **I3/I4/I11/I8/I18a 按审计建议收口**：历史表自管焦点行、信息卡键盘展开、列表键盘导航 + 搜索 Down + 刷新失能回落、成绩 pill 去 Tab 停靠与勾选、上 pane 只读区去 Tab 停靠。
2. **TableView 键盘导航不套 keyNavigationEnabled**：该属性是 ListView 的，TableView 没有；上下键自管 `_currentRow`，是唯一不改控件类型的接法。
3. **刷新按钮失能回落不做 enable 回落**：ADR-448 I5 的“按钮其间恢复可用时焦点回它”只适用于瞬时失能；刷新是异步加载，加载结束时用户早已走开，抢回焦点是打扰。只在失能下一帧、且焦点仍无家可归时回落到搜索框。
4. **焦点环不包 delegate、不改 RinUI**：见下“I11 包壳返工”。`ListViewDelegate` 自带的 `FocusIndicator` 只在行自身获焦时显，键盘导航时焦点在列表上，所以仍需显式环；环以 delegate 的子项 Rectangle 实现。
5. **ARCHITECTURE.md 本轮不同步**：未改源码结构与目录，只动 QML 表现层 + 场景；与 ADR-447/448 同款处理。

## I11 包壳返工：ListViewDelegate 不能包进外层 Rectangle（实测记录）

1. **第一版**（delegate 包进外层 `Rectangle`，环画在包壳上）：组件场景 8/8、app 场景 30/31 全绿，看似通过；但全量场景 `--all` 里 `app-load-text-chain` 第 8 步与 `app-text-hub-sources` 第 8 步各新增一条警告：`ListViewDelegate.qml:93: TypeError: Value is null and could not be converted to an object`。
2. **定位**：`ListViewDelegate.qml:93` 是 RinUI 内置 `onClicked: { ListView.view.currentIndex = index }`。delegate 被包进 Rectangle 后不再是 ListView 的直接子项，`ListView.view` 附加属性恒为 null，点行即报 TypeError；且 `highlighted: ListView.isCurrentItem` 同样取不到（选中态底色失效）。在包壳前，同一点击路径无此警告——05fee97 临时 worktree 实测：`app-load-text-chain` 9/11、`app-text-hub-sources` 14/16，两步失败均为旧弃用警告，无 TypeError。
3. **修正**：恢复 delegate 直挂 ListView，环改为 delegate 的纯 Rectangle 子项（`anchors.fill: parent`，`visible: rowDelegate.rowFocused`）。修正后重跑：两场景恢复到与改前完全相同的失败集（只剩旧弃用警告），`ListViewDelegate.qml:93` 全量消失；`component-list-panel-keyboard` 8/8、`app_typing_keyboard_nav` 30/31 不变。
4. **教训**：`ListView.view` / `ListView.isCurrentItem` 这类附加属性只在 delegate 根（ListView 的直接子项）上解析；想给 RinUI delegate 加装饰，挂子项、不要包壳。已记入本 ADR 与 `TextSourceListPanel.qml` 注释。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass3_typing_nav.py`（新，11 则）：**11 passed**（I3 表进 Tab 链/上下键/复制入口/焦点环/鼠标同步、I4 卡进 Tab 链/展开守卫/焦点环、I11 列表接线/选中入口/焦点环分离/搜索 Down/刷新回落、I8 六 pill 去 Tab 与勾选且外观保留、I18a 只读区去 Tab 停靠）。
- `ruff check` 与 `ruff format --check`（新测试文件）全过。
- ui_probe 场景（单跑核实，`no_proxy`/`NO_PROXY` 清掉后跑，见下“环境根因”）：
  - `component-list-panel-keyboard`（I11：注两行、列表两行、接线在位、行高正常、未获焦环不显）：**8/8 通过**。
  - `app_typing_keyboard_nav`（新，I3/I4/I11 行为链：打两遍范文、历史表 Down/Up 移行、Enter 复制 toast、列表 Down 移行、焦点环与选中分离、Enter 选中「中五百」进右栏、信息卡 Space 展开提示消失）：**30/31 通过**，唯一失败是末步旧警告（见下）。
  - `app_load_text_chain` / `app_text_hub_sources`（I11 回归：与改前 worktree 逐项比对，失败集完全相同——只剩旧弃用警告；`ListViewDelegate.qml:93` 已消除）：9/11、14/16。
  - 全量场景 `--all`（`hidden_files/full_scenarios_adr449.json`）：组件场景全部通过（0 警告）；app 场景失败步均为旧警告或改前已存在的两处非警告失败（`app-open-library-subscriptions` 第 9 步 tag 钉扎节点未找到、`app-profile-stats` 第 10 步 SegmentedItem 不在视口内——05fee97 worktree 同样复现，与本轮改动无关）。
- 截图：焦点环删前删后对照 3 组（`hidden_files/screenshots/adr449/`，脚本 `capture_adr449.py`；before 取自改前 HEAD，after 取自工作树）。逐组复核通过：typing-history-focus（改前历史行无环、改后第 0 行每格描 2px 主色边）、hub-list-focus（改前首行无环、改后首行描 2px 主色圆角环，与选中态左指示条分离）、hub-infocard-focus（改前卡无环、改后卡描 2px 主色圆角环）。I8 成绩条前后无视觉变化（checked 外观保留）。

## 环境根因：app 场景 InvalidURL（ADR-437 遗留，ADR-444 已定位，本轮复核）

- ADR-437 记载 app 场景装配失败 `InvalidURL: Invalid port: ':1]'`，当时“去代理重跑仍失败”记为既有环境性失败；ADR-444 已定位根因是 `no_proxy`/`NO_PROXY`：shell 环境的 `no_proxy` 含 `[fd8b:4f84:7d32:99::1]` 等括号 IPv6 条目，httpx 在 app 启动期解析它时抛 `InvalidURL`。
- 本轮复核：只清 `http_proxy`/`https_proxy`/`ALL_PROXY` 时 `typing-basic` 仍装配失败；连 `no_proxy`/`NO_PROXY` 一并清掉后装配通过、场景正常跑（`typing-basic` 6/7，唯一失败是旧警告）。**此后 app 场景统一用该清法跑**（`env -u ... -u no_proxy -u NO_PROXY`）。
- 全量测试与场景均按此清法跑；`fail_after.txt` 基线是未清 `no_proxy` 的旧环境产物（ui_probe 5 节点 ERROR），基线比对见下。

## 遗留（本轮不做）

- 审计其余缺口 I6、I10、I12–I17、I19 与 I18(b)（见 `adr448_interaction_audit.md`）留待后续 R4 第三遍轮次。
- 全量基线噪声（见下）：`TypingPage.qml` / `TextLoadHubPage.qml` / `HubMainLayout.qml` 的参数注入弃用警告（`Parameter "…" is not declared`）与 `TextLoadHubPage.qml:346` 的 `Unable to assign [undefined] to bool` 是既有噪声，非本轮引入（本轮未动三文件的信号处理函数；`app_slice_progression` 第 7 步的 `HubMainLayout.qml:146` 警告与 ADR-448 第 8 步同款）。

## 基线比对

- 全量（`hidden_files/full_run_adr449.txt`）：**6331 passed / 3 failed**（304.77s）。passed 数比 ADR-448 轮多 11（新增 pass3 测试 11 则）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 3 个失败节点全部在基线内（同一测试、同一环境根因）：`tests/ui_probe/test_app_run.py::test_real_client_boots_without_qml_errors`、`tests/ui_probe/test_scenario.py::test_every_scenario_passes`、`tests/ui_probe/test_scenarios_are_free_of_qml_noise`——与 ADR-448 同款情形，基线里是 ERROR、本轮是 FAILED，根因是真机离屏场景的 QML 噪声（参数注入弃用警告；全量输出里警告遍布全部 app 场景，每场景 6–15 条，本轮两个组件场景 0 警告），与本轮改动无关（`app_typing_keyboard_nav` 单跑只剩该末步旧警告；`app_load_text_chain` / `app_text_hub_sources` 与改前 worktree 失败集逐项相同）。
  - 基线另 31 个节点本轮未复现——与 ADR-448 同款：清掉 `no_proxy`/`NO_PROXY` 后环境恢复（update_checker 18 则与 5 个 ui_probe 节点），其余环境抖动。
- **结论：新增失败 0，可提交。**
