# ADR-451: “布局自己会说话”新主线——R4 第三遍（剩余交互缺口收口）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端打字页（pages/TypingPage.qml、typing/）与设置页（settings/）的交互缺口——载文失败持久错态、更新区块焦点、字体删除状态机、刷新进行中反馈、分片导航吞键反馈
> 前置：ADR-437–450（R4 第一遍功能确认、第二遍 UI、第三遍交互 I1–I19 盘点，I1–I9、I11、I16–I18a 已收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；审计 `~/workspace/goals/typetype-ott/hidden_files/adr448_interaction_audit.md`。

## 背景

R4 第三遍审计盘点出 20 个交互缺口（I1–I20，I20 为场景假覆盖、ADR-448 已修）。ADR-448/449/450 收口了 I1–I9、I11、I16、I17、I18a。本轮收口剩余可单轮落地的五项——I10（打字页载文失败无持久错态）、I12（更新区块焦点丢失三处）、I13（字体删除按钮状态机）、I14（刷新类操作无进行中反馈）、I19（分片导航加载中静默吞键），全部是交互接线、不改功能逻辑与文案。I15（字符统计同步 15 张卡片零进行中守卫）与 I18(b)（上 pane 高度拖动柄键盘等价）体量各成一轮，留待 ADR-452。

## 改动清单

### I10：打字页载文失败持久错误行 +「重试」（P1）

`pages/TypingPage.qml`、`typing/TypingMainLayout.qml`、新文件 `typing/TypingLoadErrorBar.qml`：此前四类载文失败只做两件事——`loadErrorMessage` 存起来（全页无任何控件渲染它）+ 瞬时 toast；toast 一过页面回到默认文本，看不出失败、没有重试入口。

- 新组件 `TypingLoadErrorBar.qml`：卡片式错误行（cardColor 底 + systemCriticalColor 边框），红字错误信息 +「重试」按钮（`highlighted`，`objectName: loadErrorRetryButton`）；`errorText` 为空时整行不占位；只负责展示与发 `retryRequested` 信号，不直接碰 appBridge。
- `TypingMainLayout` 接入：工具栏下、AI 生成条上，新增 `loadErrorText` 输入与 `loadErrorRetryRequested` 信号；行高跟内容走（单行约 36px，长文案换行撑高），不用定高。
- 失败 kind 随信号走：`TypingLoadResultHandler.failed` 由两参改为三参 `(title, message, kind)`；页面存 `loadErrorKind`，与 `loadErrorMessage` 成对清掉（成功载文时 `TypingPaneTextHandler` 已有清入口，本轮把 kind 也清掉）。
- 重试走上次载文入口（页面接线按 kind 分发）：wenlai → `loadRandomWenlaiText()`（重抽一段）；ai → `requestAiText()`（重新生成）；local 且分片模式 → `handleSliceRetypeNoDecrease()`（重打当前片）；其余 → `requestLoadText(_lastLoadSourceKey || startupTextSourceKey)`，key 都没有时不发请求。`_lastLoadSourceKey` 由页面激活 / 恢复载文时记录。
- R2 例外：用户必须立刻行动的错误，原因 + 可操作项保留在错误态区域里，不是补一段说明文字。

### I12：更新区块焦点丢失三处（P2）

`settings/UpdateSection.qml`：

- (a)「检查更新」点下即禁用（`enabled:!updateChecking &&!updateDownloading`），焦点滑到页面根，检查结束无回落。改：点下记 `_focusReturnTarget = "check"`；`onUpdateCheckFinished` 改为单出口（此前错误分支提前 return，焦点回落只走了成功路），结束时按目标回落。
- (b)「下载并安装」所在行此前 `visible: updateAvailable &&!updateDownloading`，一点下载整行消失、焦点滑走。改：行常驻（`visible: updateAvailable`），按钮失能（`enabled:!updateDownloading`）；点下记目标 `"download"`，`onUpdateStatusChanged` 的 done / error 分支结束时回落（回下载按钮；行不在或按钮仍禁用时回检查按钮）。
- (c)「忽略此版本」纯图标 ToolButton 的 ToolTip 此前只认 `dismissButton.hovered`，键盘 Tab 到它时没有任何标签可见。改：`visible: dismissButton.hovered || dismissButton.activeFocus`。
- 回落守卫复用 ADR-448 I5 的 `_focusIsHomeless()`（`Window.window.activeFocusItem` 为空或落在区块祖先链上才回落；用户加载期间已自行走开时不抢焦点）。组件根补 `id: root`（原文件无根 id）。

### I13：字体删除按钮状态机（P2）

`settings/FontManagerDialog.qml`、`settings/AppearanceSection.qml`：此前进行中标志挂在 delegate 自身的 `_deleting` 上，点下置真后全仓无人清回 false——删除失败时（`onFontRemoved(success=false)` 只触发 `loadFonts`，模型不变、delegate 不销毁）按钮永久禁用，只能关对话框重开。

- 标志改挂对话框级 `property string _deletingFontName`：删除按钮 `enabled` 绑 `_deletingFontName!== fontName`；行内按钮与焦点行 Delete 键（`_deleteCurrentRow`）两路删除入口都先置标志再调 `removeFont`。
- 回包处理：`AppearanceSection.onFontRemoved` 调对话框新函数 `notifyFontRemoved()`，成功 / 失败两路清标志；对话框还开着时焦点回字体列表（删除按钮失能瞬间焦点已滑走；失败时按钮恢复可用，成功时 delegate 随模型重建销毁）。
- 失败本身无文案回显是既有行为（`FontAdapter` 只发 `fontRemoved` 信号，无 toast 管线）：本轮只修“按钮永久禁用 + 焦点丢失”的状态机缺口，不新搭通知管线。

### I14：刷新类操作进行中反馈（P2）

- (a) 键盘设备「刷新」`settings/KeyboardDevicesSection.qml`：刷新调 GUI 线程同步 evdev 扫描（`bridge.refreshInputDevices`，docstring 自认“可能阻塞”），此前按钮无禁用、无转圈、无状态，扫描期间可重复点。改：对话框级 `_refreshingDevices` 标志，按钮禁用 + 行内 20px 固定占位转圈（ADR-439 C / ADR-450 I6b 同款）；调用经 `Qt.callLater` 递延一帧，让禁用态先画出来再进同步扫描，调用返回即清标志。同步扫描期间界面仍会冻结（与今天一致，无回归）——把扫描挪进 worker 是后端改动，不属第三遍交互范围，记入遗留。
- (b) 字提示「刷新」`settings/ZitiSection.qml`：刷新走 worker 异步（`ZitiAdapter.loadSchemes`），此前同样无禁用、无转圈、可重复点。改：区块级 `_refreshingSchemes` 标志 + `_requestZitiSchemes()` 唯一入口（初始加载与按钮共用），按钮禁用 + 行内 20px 固定占位转圈；回包两路清（`onZitiSchemesLoaded` 与 `onZitiSchemesLoadFailed`——失败只发后者，不发前者，不清会永久禁用）。

### I19：分片导航加载中不再静默吞键（P2）

`typing/TypingSegmentNavigator.qml`、`typing/TypingNotifier.qml`、`pages/TypingPage.qml`：此前 `requestRandom` / `requestPrev` / `requestNext` 在 `wenlaiLoading` 时直接 `return`，工具栏「晴发文」按钮此时是可见的禁用态，但 Ctrl+R / Ctrl+O / Ctrl+P / Ctrl+U 按下同样被吞且无提示——键盘用户分不清“键没按到”还是“加载中”。

- 三路请求加载中时改发新信号 `navigationBlockedWhileLoading()` 再返回；丢弃本身不变（加载中仍不换段）。
- 页面接信号给瞬时反馈：`typingNotifier.notifyInfo(qsTr("正在加载，请稍候"), 1600)`；通知器新增 `notifyInfo(message, duration)`（`Severity.Info`，与既有 `notifyError` / `notifySuccess` 同款入口）。

## 决定

1. **I10/I12/I13/I14/I19 按审计建议收口**：持久错误行 + 按 kind 分发的重试、更新区块焦点回落 + 下载行只禁用不消失 + 忽略按钮焦点态提示、字体删除标志上移对话框级 + 回包两路清、两处刷新禁用 + 转圈、分片导航吞键改发信号 + toast 瞬时反馈。
2. **重试分发不新开后端入口**：local 分片重试复用现成的 `handleSliceRetypeNoDecrease()`（默认 `on_fail_action` 为 retype 时重载当前片）；`advance` / `none` 动作下该入口无动作——该角无现成重载当前片的入口，见遗留。剪贴板载文失败不走本信号链，重试不处理。
3. **键盘刷新不同步 worker 化**：本轮只做交互反馈（禁用 + 转圈 + callLater 递延），同步扫描的冻结行为保持与今天一致；worker 化是后端改动，记入遗留。
4. **TypingPage 行数预算 450 → 480**：本轮页面净增 34 行（I10 重试分发接线 18 行 + `loadErrorKind` / `_lastLoadSourceKey` 7 行 + I19 阻塞 toast 接线 1 行 + 清错误成对化与入口记录 8 行），`tests/test_qml_phase4_closure.py` 预算同步上调；仍是接线与状态，无布局本体写回页面（错误行本体在 `TypingLoadErrorBar`），与 ADR-435 调 TextLoadHubPage 预算同款处理。
5. **ARCHITECTURE.md 同步本轮新增组件与改动契约**：`TypingLoadErrorBar.qml` 新文件入目录清单；`TypingSegmentNavigator`（blocked 信号）、`TypingLoadResultHandler`（failed 三参）、`TypingNotifier`（notifyInfo）、`TypingMainLayout`（loadErrorText 输入 + 重试信号）四处契约更新。设置页三处（UpdateSection / FontManagerDialog / ZitiSection / KeyboardDevicesSection）为组件内状态机改动，目录结构未变，不另列。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass3_remaining.py` 12 则通过（错误行渲染条件 + 重试接线、failed 信号三参、页面 kind 存取与四路重试分发、更新焦点目标与回落 + 下载行常驻失能 + 忽略提示焦点态、字体删除标志上移与回包清标志 + 焦点回列表、两处刷新禁用 + 转圈 + 字提示失败清标志、导航 blocked 信号三路 + Info 通知 + 页面 toast 接线）。另随改动更新 3 处既有测试（`test_qml_typing_load_result_handler.py` 的 failed 信号三参、`test_qml_typing_pane_text_handler.py` 的清错误成对化、`test_qml_no_labels_pass1_inventory_settings_typing.py` 的下载行可见条件）与 `test_qml_phase4_closure.py` 的 TypingPage 行数预算（450 → 480）。
- 全量测试：6353 passed / 3 failed（367.64s；ADR-450 轮 6341 passed / 3 failed，+12 正好是本轮新增目标测试）。3 个失败节点（`test_real_client_boots_without_qml_errors`、`test_every_scenario_passes`、`test_scenarios_are_free_of_qml_noise`）全在 `fail_after.txt` 基线内，`compare_full_run.py` 比对新增失败 0。
- 全量场景：39 个，失败 11 个，与 ADR-449 轮 `full_scenarios_adr449.json` 的 11 个同名（新增场景 `app-settings-login-entry` 在套件内同样通过）；其余 28 个通过。`app-typing-keyboard-nav` 在第一次 `--all` 轮内失败 7 步（列表空、currentIndex -1），但单跑本场景在改前 worktree 与改后 HEAD 均为 30/31（只剩旧警告步）；单独重跑 `--all`（`full_scenarios_adr451_rerun.json`）后该场景回到 30/31、失败场景仍为同名 11 个，确认第一次的 7 步失败是轮内时序抖动（该轮与截图探针并行跑，CPU 争用下列表异步加载未赶上等待超时），非本轮回归。
- ruff：`ruff check` 全仓 4 错均为既有未动文件（`docs/examples/ott-sdk-mini-client/main.py`、`ott_federation_provider.py`、`ott_rule_interpreter.py`，与 ADR-450 轮相同）；本轮改动的测试文件 `ruff check` 与 `ruff format --check` 均通过。
- 截图：`hidden_files/screenshots/adr451/` before+after 各 3 张（打字页载文失败错误行 / 字提示刷新转圈 / 更新下载行下载中常驻），目视复核通过。改前：载文失败后页面无持久痕迹、字提示刷新按钮常态无转圈、下载中整行消失只剩「准备下载…」；改后：错误行出现（红字 + 卡片边框）、刷新按钮禁用 + 20px 占位转圈出现、下载行常驻（「新版本：v9.9.9」+ 忽略 X 在位）。「重试」与「下载并安装」两个 `highlighted` 按钮在离屏截图里白字白底看不见，是已知离屏渲染 artifact（RinUI 高亮按钮的 accent 背景层离屏不渲染，与 ADR-450「登录」按钮同款），真机不受影响；按钮本身在位由探针定位（截图脚本以其为滚动锚点）与静态测试双锁。

## 已知局限与遗留

- I10 重试在 `on_fail_action` 为 advance / none 时对 local 分片失败无动作（`handleSliceRetypeNoDecrease` 只在 retype / shuffle 下有动作）； dedicated “重载当前片”后端入口是后续工作，不属第三遍交互范围。
- I14a 键盘设备刷新仍是 GUI 线程同步扫描，扫描期间界面冻结与今天一致；worker 化是后端改动，留待后续轮次。
- 审计其余缺口 I15（字符统计同步 15 张卡片零进行中守卫）、I18(b)（上 pane 高度拖动柄键盘等价）留待 ADR-452。
