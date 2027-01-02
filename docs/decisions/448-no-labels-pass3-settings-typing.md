# ADR-448: “布局自己会说话”新主线——R4 第三遍（设置页/打字页交互收口）+ S16 图表空态句收口

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端设置页（settings/）与打字页（typing/）的交互 + 图表空态句
> 前置：ADR-437–447（R4 第一遍功能确认、第二遍 UI、第三遍交互 I1–I19 盘点）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

R4 第三遍（交互）的审计（`~/workspace/goals/typetype-ott/hidden_files/adr448_interaction_audit.md`，2026-11-23）盘点出 20 个交互缺口（3 P0、8 P1、8 P2 + 1 测试缺口 I20）。本轮收口审计建议的 5 项（I1、I2、I7、I5、I9），并收口 ADR-447 的遗留 S16 图表空态句（7 处，ADR-445 表中判“删”但未进 53 条 pin，本轮先补 pin 再删）。

## 改动清单

### S16 图表空态句：删 7 处，图表空时整体折叠

| # | 改动 | 空态如何表达 |
|---|---|---|
| S16-1～6 | 删 6 张单字历史折线图的空态句「暂无有记录天，折线图无点可画（无记录天不画成 0% / 0）」（`DailyCharHistoryChart.qml`、`DailyCharHistoryMetricChart.qml`、`DailyCharHistoryRangeChart.qml`、`DailyCharHistoryErrorCountChart.qml`、`DailyCharHistoryCorrectCountChart.qml`、`DailyCharHistoryTotalTimeChart.qml`） | 图表根加 `visible: hasData`，空时整张图塌陷（布局自动忽略不可见项，ADR-447 S12 同款机制）；空态仍由下方保留句表达——S15「暂无轨迹（区间内无记录天）」与逐日文本明细 |
| S16-7 | 删区间对比增量图空态句「暂无达标字（需两区间均达标且错误率有变化）」（`DailyRangeComparisonDeltaChart.qml`） | 同款：根加 `visible: hasData`，`preferredChartHeight` 空态分支 44 → 0；空态仍由保留句「暂无达标字（需两区间均至少 N 次才进榜）」表达 |

删掉的 7 句原文一字不改移入各文件根部注释——Phase 30–36 收口测试用 `in text` 断言这些措辞，注释承载设计说明、不属于用户可见文案（ADR-447 同款处理）。盘点测试补 `INVENTORY_PINS_REMOVED_CHARTS_S16`（7 则 pin）+ `test_chart_empty_state_collapses`；计数测试 53 → 60（ADR-445 的表漏计了 S16——它是第 54 项删改，不在 11 个区块文件范围内）。

### I1：8 个对话框，Esc 关窗三件套（P0）

`focus: true` + `closePolicy: QQC.Popup.CloseOnEscape` + 内容根 `Keys.onEscapePressed: close() + event.accepted = true`（H9 同款，抄 `SubscriptionsDialog` / `SourceInfoDialog` / `RepoConfigDialog` 的既有写法）。此前 8 个对话框全靠 Qt 默认行为：对话框本身获焦时 Esc 尚可关，框内控件获焦时 Esc 无人接。

| 对话框 | 位置 |
|---|---|
| 字体管理 | `FontManagerDialog.qml`（id root） |
| 键盘设备管理 | `KeyboardDevicesSection.qml`（keyboardManagerDialog） |
| 晴发文登录 | `WenlaiSection.qml`（wenlaiLoginDialog；另加 `onOpened: wenlaiUsernameField.forceActiveFocus()`） |
| 字符统计同步 4 个确认框 | `CharStatsSyncSection.qml`（restoreConfirmDialog / dailyDetailConfirmDialog / dailyDetailRestoreConfirmDialog / dailyDetailDeleteConfirmDialog） |
| 分片进度恢复 | `SliceProgressRestoreDialog.qml`（id root） |

事前核实：`restoreRejected` 信号全仓无监听，Esc → `close()`（不发 rejected）安全，与 ADR-442 一致；4 个 CharStats 确认框的按钮本来就是 plain `.close()`。

### I2：字体列表改 ListView，键盘可选字体（P0）

`FontManagerDialog.qml`：`QQC.ScrollView` + `ColumnLayout` + `Repeater` 改 `ListView`（ADR-439 同款，抄 `SubscriptionsDialog.qml`）：`keyNavigationEnabled: true`、`activeFocusOnTab: true`、获焦且 `currentIndex < 0` 时置 0；`Keys.onReturnPressed/onEnterPressed/onSpacePressed` → `_selectCurrentRow()`（与点行同一入口 `fontSelected`）；`Keys.onDeletePressed` → `_deleteCurrentRow()`（内置字体跳过，`_deleting` 状态 + `appBridge.removeFont`）；焦点行 2px 主色描边（与「当前字体」3px 主色条 + 加粗选中态分离）；鼠标点行同步 `currentIndex` + `forceActiveFocus()` + 选中；行内删除按钮 `activeFocusOnTab: false`（键盘删除走 Delete 键）。delegate 不声明 `required property`，`index`/`model` 隐式可用（ADR-442 J8 陷阱）。

### I7：错误块移出 ListView，错态 + 重试终于能渲染（P0）

`TextSourceListPanel.qml`：错误块（错误文本 +「重试」按钮）此前是 `ListView` 的直接子项，而 ListView 本身 `visible: root.errorText.length === 0`——出错时列表连同错误块一起隐藏，T14 例外保留的「错误行 + 重试」在 UI 上根本不存在。改：错误块改为与列表平级的 `Item`（`visible: root.errorText.length > 0`，内层居中），重试按钮 `id: errorRetryButton` / `objectName: "listErrorRetryButton"` / `onClicked: root.refreshRequested()`。空态文本仍留在 ListView 内（仅 count===0 且无错且非加载时显示）。

### I5：切片导航按钮只禁用不消失，失能时焦点回落（P1）

`SliceStatusBar.qml`：删三按钮的 `visible: enabled`（到首段 / 末段 / 非分片模式只禁用不消失，焦点不再滑到页面根——ADR-439 I4 同款）；加 `id: prevSliceButton / randomSliceButton / nextSliceButton`；失能时下一帧交接焦点（回落顺序 next → prev → random）。

**本轮最深的坑（三次返工，见下“验证·I5 时序”）**：失能瞬间 Qt 已先清掉按钮焦点——`onEnabledChanged` 里 live 的 `activeFocus` 恒为 false，所以第一版 `if (!enabled && activeFocus)` 交接恒不触发；改成 `Qt.callLater` 延迟判定后，焦点归属判据又错了两次：焦点失能后落在页面根 `QQuickRootItem "Main"`，不是 `win.contentItem`；而 QML 侧 `parentItem` 读不到（恒 falsy），祖先链须走 `parent`。最终形态：`_refocusAfterDisable`（按钮其间恢复可用时焦点回它）+ `_focusIsHomeless`（`activeFocusItem` 为空、或落在状态条的 `parent` 祖先链上才算无家可归；焦点已有去处时不抢）。

### I9：AI 生成结束焦点回归（P1）

`TypingSignalConnections.qml`：新增 `signal aiTextLoadingFinished`，由活跃守卫的 Connections 在 `onAiTextLoadingChanged()` 里只在 `!root.bridge.aiTextLoading` 时转发（与 I1 的 H9 信号同款“只转发结束一刻”）。`TypingPage.qml`：`onAiTextLoadingFinished:`——若 `!typingMainLayout.activeFocus`，`Qt.callLater(lowerPane.focusInput)`（callLater 等 `lowerPaneEnabled` 绑定先 settle；`LowerPane.focusInput()` 自带 `!readOnly && enabled` 守卫）。`typingMainLayout.activeFocus` 为真表示焦点在本页任一控件上，用户生成期间已走开时不抢焦点（ADR-439 D 同款条件）。

## 附带改动（场景可定位性）

- 给场景要定位的控件加 `objectName`（ADR-439 D 同款）：`fontManagerDialog` / `fontListView` / `selectedFontLabel`（对话框顶部选中字体文本）、`sliceStatusBar`、`textSourceListPanel` / `textSourceListView`。`objectName` 不影响渲染与布局。
- `SliceStatusBar.qml` 加 `import QtQuick.Window 2.15`（`Window.window` 需显式导入，`HistoryArea.qml` 同款）。

## 决定

1. **I1/I2/I7/I5/I9 按审计建议收口**：8 对话框 Esc 三件套、字体列表 ListView 化、错误块移出 ListView、导航按钮禁用不消失 + 焦点回落、AI 生成结束焦点回归。
2. **S16 先补 pin 再删**：7 句空态句删，原文进注释，图表空时整体折叠；空态信息由保留句承接，不丢信息。
3. **I5 的焦点交接不看 live 焦点**：失能当下与下一帧的焦点状态都不可靠（Qt 先清焦点、焦点落点是页面根而非 `contentItem`），改判“焦点是否无家可归”（祖先链判定），焦点已有去处时不抢。
4. **ARCHITECTURE.md 本轮不同步**：未改源码结构与目录，只动 QML 表现层 + 场景；与 ADR-447 同款处理。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass3_settings_typing.py`（新，12 则）：**12 passed**（I1 八对话框三件套表、I2 ListView/键盘动作/焦点环/鼠标同步、I7 错误块平级 + 重试 id、I5 无 `visible: enabled` + 回落顺序 + 延迟判定、I9 转发守卫 + 页面接线）。
- 目标测试 S16：inventory + Phase 30–36 + 32 共 **224 passed**（`INVENTORY_PINS_REMOVED_CHARTS_S16` 7 则 + `test_chart_empty_state_collapses` + 计数 53 → 60）。
- `ruff check` 与 `ruff format --check`（3 个改动测试文件）全过。
- ui_probe 场景（单跑核实）：
- `component-slice-status-focus`（I5 状态表：首段/末段/非分片模式失能不消失）：**12/12 通过**。
- `component-list-panel-error`（I7：错误文本 + 重试可见可用、列表隐藏、清除后恢复）：**7/7 通过**。
- `app_settings_interactions`（I2：Tab×2 进列表、Down 移行、Enter 选中第二行字体顶部文本切换；I20：Esc 后标题节点消失）：**21/21 通过**。
- `app_slice_progression`（I5：点「上一段」回第 1 段，焦点落到下一段）：22/23，唯一失败是第 8 步旧警告（见下“基线比对”）。
- 截图：S16 删前删后对照 2 组（`hidden_files/screenshots/adr448/`，脚本 `capture_s16.py`；before 取自 HEAD `9f7baaf` 的临时 worktree，after 取自工作树）。逐组复核通过：s16-char-history（删前两张图各带「暂无有记录天，折线图无点可画（无记录天不画成 0）」，删后图表整体折叠、只剩保留的逐日文本与状态句）、s16-range-comparison（删前增量图带「暂无达标字（需两区间均达标且错误率有变化）」，删后折叠、只剩保留句「暂无达标字（需两区间均至少 5 次才进榜）」）。

## I5 时序：三次返工的实测记录

1. **第一版**（`onEnabledChanged: if (!enabled && activeFocus)`）：app 场景第 22 步失败。探针（`/tmp/probe_adr448_i5.py`）证实：点「上一段」回第 1 段后焦点落在窗口根 `QQuickRootItem`，`prev.activeFocus=false`、`next.activeFocus=false`、`typingInput.activeFocus=false`——`onEnabledChanged` 触发时焦点已被 Qt 清掉，`activeFocus` 条件恒假。页面没有切片切换抢焦点的处理，焦点是真的在失能瞬间丢了。
2. **第二版**（`Qt.callLater` + 判 `activeFocusItem === win.contentItem`）：仍失败，且引入 `win.contentItem()` TypeError（QML 里 `contentItem` 是属性不是方法）。修属性访问后仍失败：探针日志显示 callLater 那一刻 `activeFocusItem` 是 `QQuickRootItem "Main"`，不是 `win.contentItem`——“无家可归”的判据认错了对象。另发现组件模式离屏无窗口、`forceActiveFocus` 恒不生效（组件场景初版两步焦点断言因此失败）：组件场景改测状态表，焦点交接只走 app 场景。
3. **第三版**（祖先链判定）：初版走 `parentItem`——QML 侧读不到（walk 0 步）。改走 `parent` 链：第 13 步命中 "Main"，`isItem=true`，`forced next, activeFocus=true`，app 场景第 22 步通过。另修两个场景 bug：下一段文本实为 `"下一段[C^P] →"`（非 `"下一段 →[C^P]"`）；上一段使能条件是 `sliceIndex > 1`（sliceIndex 从 1 开始，1 为首段），场景须用 2→1 而非 1→0。
4. **附带发现**：`contentItem` 在 QML 里是属性；`parentItem` 在 QML 里读不到；无 `timeout_ms` 的 assert 只求值一次（I20 断言须带 `timeout_ms: 5000` 轮询，关窗动画稍慢就误判——已给 I20 与 I5 焦点断言补上）。以上四点已记入本 ADR 与对应注释/测试。

## 遗留（本轮不做）

- 审计其余缺口 I3、I4、I6、I8、I10–I19（见 `adr448_interaction_audit.md`）留待后续 R4 第三遍轮次；I20 已随 app 场景修好（Esc 断言改为 `exists: false` + 轮询超时）。
- S16 截图脚本过程问题（记进脚本头）：空日期是非法的（Service 校验 `YYYY-MM-DD`，空串报 `day must be YYYY-MM-DD (got '')`）；页面上有 12 个同 placeholder 的日期框，按顺序/路径定位脆弱——脚本直接调桥接层加载（与按钮同一入口），before worktree 不必为截图改 QML。
- 全量基线噪声（见下）：`TypingPage.qml` 参数注入弃用警告（`Parameter "…" is not declared`）与 `HubMainLayout.qml:146` 同款警告是既有噪声，非本轮引入（本轮未动 TypingPage 的信号处理函数，只在 `onAiTextLoadingFinished` 块内加 I9 接线；`app_slice_progression` 第 8 步失败即此警告）。

## 基线比对

- 全量（`hidden_files/full_run_adr448.txt`）：**6320 passed / 3 failed**（284.14s）。passed 数比 ADR-447 轮多 20（新增 pass3 测试 12 则 + S16 pin 7 则 + 图表折叠测试 1 则）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 3 个失败节点全部在基线内：`tests/ui_probe/test_app_run.py::test_real_client_boots_without_qml_errors`、`tests/ui_probe/test_scenario.py::test_every_scenario_passes`、`tests/ui_probe/test_scenarios_are_free_of_qml_noise`——与 ADR-437/445/446/447 同款情形，基线里是 ERROR、本轮是 FAILED，同一测试、同一环境根因（真机离屏场景的 QML 噪声：`Parameter "…" is not declared` 弃用警告；全量输出里警告遍布全部 app 场景，每场景 6–14 条，本轮两个组件场景 0 警告；`app_slice_progression` 第 8 步的 `HubMainLayout.qml:146` 警告同款），与本轮改动无关（I5 的切片场景单跑只剩该第 8 步旧警告；I2/I20 的设置场景单跑 21/21 通过）。
  - 基线另 31 个节点本轮未复现——其中 update_checker 18 则与 5 个 ui_probe 节点是清掉 `no_proxy`/`NO_PROXY` 后环境恢复（ADR-444 已定位的根因），其余环境抖动。
- **结论：新增失败 0，可提交。**

