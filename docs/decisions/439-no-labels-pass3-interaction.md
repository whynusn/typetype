# ADR-439: “布局自己会说话”新主线——R4 第三遍（交互收口：键盘可达 + 反馈时序 + 焦点回归）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库四页（发现页、订阅管理、添加订阅弹窗、目录预览）
> 前置：ADR-437（盘点表 + R4 第一遍功能确认）、ADR-438（R4 第二遍删 13 条文字 + 3 条改布局表达）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

R4 第二遍删掉了四页 13 条文字、改了 3 处布局表达，信息改由布局承接。删文字之后，第三遍按 R4 只动交互细节：焦点顺序、键盘可达、反馈时序、三种状态——补上第二遍暴露、且 H9（ADR-433）未覆盖的键盘与焦点缺口。本遍**不改任何文案、不改功能逻辑、不改布局**：删掉的文字不回来，按钮与状态机原样。

盘点（逐页实查 QML，行号以本轮核对的 HEAD 5b42d74 为准）：

| # | 缺口 | 证据 |
|---|---|---|
| I1 | 发现页列表只能鼠标点「订阅」——键盘用户够不到发现页的主动作 | H9 只做了面板列表；`discoveryList` 无 `keyNavigationEnabled` / `activeFocusOnTab` / `Keys`，Tab 链到排序框即止 |
| I2 | 订阅管理列表只能鼠标点行内开关/按钮——键盘用户够不到「管理」「去确认」与启用开关 | `repoList` 同样无键盘接线；Tab 链到「添加订阅」即止，整列表被跳过 |
| I3 | 添加订阅「预览」点下无进行中反馈，可重复点；「确定」提交中可重复点，输入框回车在提交未决时能二次 accept 关窗 | 预览按钮启用条件无进行中守卫；`_submitUrl()` 等待中返回 true，`onAccepted` 重入时仍走 accept 路径 |
| I4 | 会消失/禁用的按钮点下后焦点无去向：发现页「清除筛选」/搜索 ✕、面板「清除搜索」消失后焦点滑到对话框根/面板根；刷新/错误重试按钮加载期禁用、焦点滑走 | 四处 `onClicked` 均无焦点交接；刷新按钮 `enabled: !loading`，错误重试按钮随错态隐藏 |
| I5 | 组头刷新/详情按钮（面板 delegate 内）键盘够不到 | delegate 内 ToolButton 不在 Tab 链里；键盘用户可用头行「刷新全部」与 Enter 展开/载入走完主旅程，组级刷新/详情暂无键盘等价——**本遍不做**，见“不改什么” |

## 决定

### A. 发现页列表键盘可达（I1）

1. `discoveryList` 开 `keyNavigationEnabled: true`、`activeFocusOnTab: true`；Tab 链 pin 住：搜索框 → 标签筛选 → 排序 → 列表（`sortCombo KeyNavigation.tab: discoveryList`，列表 `backtab: sortCombo`）；搜索框 Down 直接进列表（焦点行从首行起，面板同款）。
2. Enter/Space 调 `_subscribeCurrentRow()`：当前行未订阅且不在订阅中才发订阅；已订阅 / 正在订阅再按不做事；失败行再按即重试（`_subscribeHub` 清旧错重发）。上下键留给 `keyNavigationEnabled`，不另接。
3. 焦点环：delegate 改 Item 包裹（环才能叠在内容上，行高仍由内容决定），行内加 2px 主色描边，`visible: rowFocused`（`ListView.isCurrentItem && discoveryList.activeFocus`），与「已订阅」禁用态分离——焦点在列表不在行内按钮上，订阅按钮禁用时焦点不丢。
4. H1 语义不变：`root.close()` 全文件仍恰好一处且只在 Esc 处理器里。

### B. 订阅管理列表键盘可达（I2）

1. `repoList` 开 `keyNavigationEnabled: true`、`activeFocusOnTab: true`；Tab 链 pin 住：添加订阅 → 列表（`subscriptionAddButton KeyNavigation.tab: repoList`，列表 `backtab` 回添加订阅）；焦点行从首行起。
2. Enter 调 `_activateCurrentRow()`：pending 行直达信任确认（行内「去确认」按钮的键盘等价，`manageRequested(..., focusTrust=true)`），其余行打开管理。Space 调 `_toggleCurrentRowEnabled()`：与 Switch 同款 `appBridge.setRepoEnabled(url, !enabled)`——Switch 本身不在 Tab 链里，键盘用户否则够不到它。
3. 焦点环：delegate 根 Rectangle 内加 2px 主色描边（`visible: row.rowFocused`，H9 面板同款）；鼠标点行同步键盘焦点行（`currentIndex = index` + `forceActiveFocus()`，H9 同款）。

### C. 添加订阅反馈时序（I3）

1. 预览进行中：新增 `_previewing` 标志；点「预览」即置真，按钮禁用防重复点，行内转圈占位 20 px（出现/消失不推挤后面的按钮）；`onRepoManifestPreviewed`（成功或失败）与 `onOpened` 清掉。
2. 提交中锁定：「确定」按钮 `enabled: !root._awaitingAdd`；URL 输入框 `readOnly: root._awaitingAdd`（只读仍可获焦，焦点不丢；失败重开时 `_awaitingAdd` 已清零，自动恢复可编辑）。
3. `_submitUrl()` 等待中改返回 false：提交中的回车/确定不再触发 `accept()`，对话框不会在提交未决时被二次 accept 关掉；防重入语义不变（`addRepo` 仍只发一次，`onAccepted` 兜底仍走同一函数）。H3 测试对应断言同步更新（见“验证”）。

### D. 焦点回归（I4）

1. 会消失的按钮点下后焦点回搜索框（自然的下一步是重输关键词）：发现页「清除筛选」与搜索 ✕、面板无匹配「清除搜索」，`onClicked` 末尾 `searchField.forceActiveFocus()`。
2. 加载后焦点回落（刷新/错误重试）：新增 `_focusReturnTarget`（`"" | "refresh" | "refreshAll" | "errorRetry"`），点下时记目标；加载结束时若焦点已不在本页任何可获焦控件上（滑到了对话框根/面板根），回落到发起处；焦点若在搜索框等处，说明用户加载期间已自行走开，不抢。
   - 发现页：两路索引回调（到达/失败）末尾调 `_maybeRestoreFocus()`，回落到刷新按钮（新增 `id: refreshButton` + `objectName: "discoveryRefreshButton"`）。
   - 面板：`onLoadingChanged`（`!loading` 时）调 `_maybeRestoreFocus()`；错误重试回落分三路——错还在回重试按钮（新增 `id: errorRetryButton` + `objectName: "repoErrorRetryButton"`），错没了回列表首行，列表也空了回空态「添加订阅」按钮（新增 `id: emptyAddRepoButton`）。

## 不改什么

- 文案：本遍零文案改动；ADR-438 的 16 条删/改与 6 条例外保留原样，盘点消项测试仍全绿。
- 功能逻辑：订阅/预览/刷新/信任流程、模型行结构、后端一律不动；键盘路径只用既有 QML 函数与桥接调用（`_subscribeHub` / `manageRequested` / `setRepoEnabled` / `refreshRequested`）。
- 布局：不改分组、间距、尺寸；焦点环是叠加描边，不占位。
- I5（组头刷新/详情按钮键盘等价）：本遍不做——delegate 内按钮进 Tab 链会打乱 H9 的“列表整体进出” Tab 模型，合适的等价键位（行内快捷键）需另立决策；键盘主旅程（找文本 → 选中 → 载入、刷新全部、订阅、信任确认）本遍已闭环。留待后续。
- H9 接线：面板列表的上下键、回车/空格/左右键、Tab 链原样保留；H1 关窗语义原样保留。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass3_interaction.py`（新，14 则）与 9 个关联测试文件共 **90 passed**（含发现页/订阅管理键盘接线、焦点环、焦点回归、预览/提交时序、H9/H1 回归守卫）；`ruff check` / `ruff format --check`（改动的两个测试文件）全过；`src/backend` 的既有 ruff 发现本轮未动（不在改动范围内）。
- ui_probe：`tests/ui_probe/` **19 passed / 3 failed**（组件场景 12/12 全过，含新增 `component-discovery-keyboard`：键盘订阅当前行、正在订阅/已订阅再按不做事、失败行再按重试；app 键盘场景 `app-open-library-keyboard` 通过）；3 个失败与 ADR-437/438 基线同款（见下“基线比对”）。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr439.txt`）：**6189 passed / 3 failed / 0 errors**（231.0s），与基线逐项比对，**新增失败 0**（见下“基线比对”）。
- 截图对照（`hidden_files/screenshots/adr439/`，after-only：第三遍不改文案，无删前删后对照；焦点环与进行中反馈只在改后存在）：
  - `subscriptions-focus-row.png`：Tab 进列表（Close → 添加订阅 → 列表），焦点环落在首行 pending 行。
  - `discovery-focus-row.png`：Tab 进列表（Close → 刷新 → 搜索 → 标签筛选 → 排序 → 列表），焦点环落在首行。
  - `discovery-subscribe-keyboard.png`：焦点行按 Enter 后行内变「已订阅 ✓」+ 顶部成功 toast（H1 闭环从键盘同样走通；本轮未改订阅逻辑）。
  - `addrepo-previewing.png`：预览进行中——「预览」旁转圈在位（按钮禁用态由静态测试锁死）。
  - `addrepo-submit-locked.png`：提交中锁定态——离屏下「确定」按钮白字白底 artifact（H3 已记）使禁用态在像素上无法与启用态区分，锁定以静态测试（`enabled: !root._awaitingAdd` / `readOnly: root._awaitingAdd`）为准，不以截图为准。
  - 截图复核发现并已修：首版 Tab 次数各少一次（焦点停在排序框/添加订阅按钮上），原因是对话框 Tab 链先过页脚 Close 按钮；脚本已按 3 次 / 6 次修正并重拍验证（见 `capture_adr439.py` 注释）。离屏对话框背景透明、与下层重叠是已知离屏渲染 artifact（见 MEMORY），不是产品 bug。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr439.txt`）：**6189 passed / 3 failed / 0 errors**（231.0s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - passed 由 6149 增至 6189，+40：其中 +14 为本轮新增测试（`test_qml_no_labels_pass3_interaction.py`）；其余 +26 为基线环境节点本轮未复现（更新检查器网络测试等既有环境性波动，与 ADR-437/438 轮同款）。
  - 3 个失败节点全部在基线内：`test_app_run.py::test_real_client_boots_without_qml_errors`（唯一告警是 `TypingPage.qml:257` 的 `Parameter "key" is not declared`，ADR-433 已记为既有）、`test_scenario.py::test_every_scenario_passes` 与 `test_scenarios_are_free_of_qml_noise`（场景套件 19 passed / 10 failed；10 个问题全部是既有模式——9 则“全程无新增 QML 噪声”告警均来自 `TypingPage.qml` / `TextLoadHubPage.qml` / `HubMainLayout.qml` 的旧式信号处理器警告（ADR-433 已记），另 2 则为 `app-open-library-subscriptions` 的「不支持 tag 钉扎」定位失败与 `app-profile-stats` 的「按月」越界点击（ADR-433 18:44 轮经 git stash 对照确认为既有环境性失败）；本轮改动的 4 个文件在全量日志中零出现）。
  - 基线中另 31 个节点本轮未复现，属环境抖动（与 ADR-437/438 轮相同的波动口径）。
- **结论：新增失败 0，可提交。**
