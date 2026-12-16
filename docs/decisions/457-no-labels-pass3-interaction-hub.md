# ADR-457: “布局自己会说话”新主线——载文中心 R4 第三遍（交互收口）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端载文中心（TextLoadHubPage + hub/ 全部子系统 + InstantSourcePanel / WenlaiSourcePanel / AiSourcePanel + 本地文章管理两对话框）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-455（载文中心盘点 + R4 第一遍）、ADR-456（R4 第二遍）；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 的结论不推翻；审计见 `~/workspace/goals/typetype-ott/hidden_files/adr457_interaction_audit.md`。

## 背景

ADR-455/456 已完成载文中心六 tab 的 R4 第一遍（功能确认）与第二遍（删 6 条文字 + 4 条改布局表达）。本轮是 R4 第三遍（只动交互）：按 ADR-448 审计 I1–I20 的既定模式，对载文中心做焦点顺序逐项核对、键盘可达、反馈时序审计，修其中 6 项（H1、H2、H3、H4、H6、H7），不改文案与功能逻辑。审计的 I1–I20 在设置页 / 打字页侧已由 ADR-448–452 全部收口；载文中心侧的列表键盘（TextSourceListPanel，ADR-449 I11）、信息卡键盘（ADR-449 I4）、其余对话框 H9（ADR-439/442/448）此前已齐，本轮只补载文中心自有的缺口。

## 决定

1. **H1：删除确认对话框补 H9 三件套**（`HubDeleteArticleDialog.qml`，P0）——此前 `focus` / `closePolicy` / `Keys.onEscapePressed` 全缺，Esc 按下毫无反应，焦点也不进对话框。补 `focus: true` + `closePolicy: QQC.Popup.CloseOnEscape` + 内容根 `Keys.onEscapePressed` 兜底（HubAddRepoDialog 同款结构，内容 Text 包进 ColumnLayout 挂 Keys）；补 `objectName: "deleteArticleDialog"` 供探针定位。确认文本与 `bridge.deleteLocalArticle` 调用不动。
2. **H2：重命名对话框补 H9 三件套 + 输入框 Enter 提交**（`HubRenameArticleDialog.qml`，P0）——此前 `closePolicy` 与 Keys 兜底全缺，Esc 不关窗；`onOpened` 已把焦点给输入框（本轮不另动）。补 `focus: true` + `closePolicy` + 内容根 Keys 兜底；TextField 补 `onAccepted: root.accept()`，与标准「确定」同一入口（此前输入框里 Enter 无事发生，必须 Tab 到「确定」，ADR-450 I6 同款漏网）；补 `objectName: "renameArticleDialog"` / `"renameTextField"` 供探针定位。
3. **H3：即时源主操作按钮加载结束焦点回落**（`components/InstantSourcePanel.qml`，P1，晴发文「随机一篇」/ AI「生成一篇」共用）——按钮 `enabled: actionEnabled && !loading`，点下后加载开始即失能，焦点滑到页面根，失败留本页可重试时焦点不回来。照 ADR-451 I12：onClicked 记 `_focusReturnTarget = "action"`；`onLoadingChanged` 由真变假时焦点仍无家可归（`_focusIsHomeless`，SliceStatusBar 同款：activeFocusItem 为空或落在面板祖先链上）才回按钮；用户其间已走开 / 载文成功跳打字页时不抢焦点。按钮加 `id: actionButton`。
4. **H4：右栏操作区三处**（`HubActionBar.qml`，P1）：
   - (a)「刷新」`enabled: !currentSourceLoading`：点下记 `_focusReturnTarget = "refresh"`，加载结束焦点仍无家可归才回此按钮；按钮加 `id: refreshButton` + `objectName: "actionBarRefreshButton"`。
   - (b)「载入跟打」联邦载入中失能：点下记 `"load"`，联邦载入结束焦点仍无家可归才回此按钮；两路加载结束各清各的目标（`onCurrentSourceLoadingChanged` / `onFederatedContentLoadingChanged` 都调 `_maybeRestoreFocus`，目标为空直接返回）；目标不可用时回另一路按钮。
   - (c)「继续上次进度」只禁用不消失（ADR-448 I5 同款）：`visible` 由 `supportsProgress && canContinue` 改为只取 `supportsProgress`，`enabled` 仍取 `canContinue`；未继续态由置灰表达。按钮加 `id: continueButton` + `objectName: "actionBarContinueButton"`。
   - 附带：错误复制图标按钮的悬停提示获焦时也显示（`visible: parent.hovered || parent.activeFocus`，ADR-451 I12c 同款）——图标按钮无文字，提示是其唯一名称。
5. **H6：标题行编辑行只禁用不消失**（`HubHeaderBar.qml`，P1）——此前行 `visible` 绑 `supportsEdit && hasSelected`，删除文章成功后选中清空、整行消失，焦点若在重命名 / 删除按钮上（删完对话框关闭、焦点按 Qt 恢复回发起按钮），发起按钮已不存在，焦点滑到页面根。改为行 `visible` 只取 `supportsEdit`，按钮 `enabled: hasSelected && !selectedIsBundled` 不变；未选中态由置灰图标表达，与 K3/K4 按钮置灰一致；行在不支持编辑的来源下仍整体隐藏。两按钮补 `objectName: "hubHeaderRenameButton"` / `"hubHeaderDeleteButton"` 供探针定位；悬停提示获焦时也显示（同 H4 附带）。
6. **H7：页面激活焦点锚点**（P2）——激活编排此前只发加载信号，不设焦点；键盘用户进页后 Tab 起点在窗口根，无确定锚点。`HubActivationHandler` 加 `focusSwitcherRequested` 信号（激活末尾发），页面接线以 `Qt.callLater` 调 `hubMainLayout.focusCurrentSourceItem()`（页面刚激活时切换器可能还没完成布局/启用，TypingActivationHandler 同款递延）；`HubMainLayout` 转发到 `HubSourceSwitcher.focusCurrentItem()`（`Container.itemAt(currentIndex)` 取当前 tab 项强制获焦）。鼠标用户无视觉变化（SegmentedItem 无焦点环绘制，当前 tab 的选中态即视觉锚点）。
7. **H5 不修（探针已排除）**：顶部六 tab 方向键——初判 RinUI Segmented（TabBar + TabButton）源码无方向键接线，但 ui_probe 探针实测（临时场景，6/6 通过）：点「本地文库」聚焦后按 Right，「我的订阅」出现、「文章」标题消失——**QQC2 TabBar 原生支持方向键切 tab**，不另接线。切换器六 tab 项各补 `objectName: "hubSourceTab-<key>"`（+ 根 `objectName: "hubSourceSwitcher"`）供探针定位；静态测试钉住切换器内无方向键处理（本审计以探针结果为准，不以源码 grep 为准）。
8. **反馈时序已闭环，不修**：即时源加载有 BusyIndicator + 失败 errorText 行；联邦载入有 Busy +「已等 N 秒」+ 45 秒超时错误（H4 例外保留）；来源加载中左栏列表头有 BusyIndicator；以上均在 ADR-455 第一遍核实。
9. **ARCHITECTURE.md 本轮不同步**：无新文件、无目录结构与组件归属变化；H4/H6 的 visible/enabled 契约改动是组件内接线，由本 ADR + 静态测试锁死（ADR-449/450 同款处理）。ARCHITECTURE.md 第 501 行的 R4 第三遍摘要句仍是准确的高层陈述。

## R5 验收：截图对照与场景走查

- 截图（`~/workspace/goals/typetype-ott/hidden_files/screenshots/adr457/`，脚本 `capture_adr457.py`）：before/after 各 3 组。H6 是唯一可见布局变化——本地 tab 未选中时，改前标题行无编辑图标、改后重命名/删除图标置灰在位（before 全图 + after 全图 + after 标题行裁剪，目视复核通过，其余布局一致）；两对话框改前改后渲染一致（删除确认「确定要删除文章「未选择文章」吗？此操作不可撤销。」、重命名预填「未选择文章」全选高亮，输入框独占一行；「OK」白字白底是已知离屏渲染 artifact，与 ADR-450「登录」按钮同款，真机不受影响；对话框背景不透明，无 ADR-435 式透明重叠）。before 用改前 HEAD（4d5fdd2）worktree 跑同一脚本；worktree 已删。
- 场景（`tools/ui_probe/scenarios/app-hub-interaction-pass3.yaml`）：20/20。种子内置离线仓库 + 一个非内置本地文章（`data:texts/scenario-article.txt`；内置示例是 bundled 项，重命名/删除按钮对它禁用，走不到对话框）：H7 激活后焦点落在当前 tab 项上；H6 未选中时两按钮可见但禁用；点选文章后重命名按钮可用；Space 激活开重命名对话框，输入框已聚焦（wait until，入场动画时序，ADR-450 同款）；`type mode: set` 改名后输入框 Enter 提交，列表出现「改名后文章」；Space 激活开删除对话框，Esc 关闭，文章仍在列表。按钮激活一律用 Space（离屏下标题行 ToolButton 的合成鼠标点击到不了 onClicked，探针已定位：点击坐标在视口内、按钮 enabled，但对话框不开；键盘 Space 激活正常；真机鼠标亦然——与 ADR-442「QQC2 按钮由 Space 激活」一致）。本场景不断言 no_new_messages（ADR-442 同款处理：打开载文页即有既有旧式信号处理器警告，与本遍无关）。
- 静态契约：新文件 `tests/test_qml_no_labels_pass3_interaction_hub.py`（H1/H2/H3/H4/H6/H7 接线断言 + objectName 钉点 + 切换器无方向键处理断言）；既有契约随 ADR 更新两处（`test_qml_hub_action_bar.py` 继续按钮 visible 契约、`test_qml_hub_header_bar.py` 编辑行 visible 契约）+ 激活信号清单补 `focusSwitcherRequested`。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass3_interaction_hub.py`（新）+ `test_qml_hub_action_bar.py` + `test_qml_hub_header_bar.py` + `test_qml_hub_activation_handler.py` + `test_qml_hub_source_switcher.py` + `test_qml_no_labels_pass1_inventory_hub.py`，67 passed（2026-11-24 04:44 轮复核上一轮未提交工作时跑出；其中新文件 13 则，接线断言 + objectName 钉点 + 切换器无方向键处理断言）。
- 场景：`tools/ui_probe/scenarios/app-hub-interaction-pass3.yaml` 20/20（警告 10，均为 TypingPage / TextLoadHubPage 既有旧式信号处理器警告，与本遍无关；本场景不断言 no_new_messages，ADR-442 同款处理）。
- ruff：本轮改动的 6 个 Python 测试文件 check / format 全过；全仓 `ruff check .` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py`、`ott_federation_provider.py`、`ott_rule_interpreter.py` 的模块中 import）与 `ruff format --check` 3 处待格式化（`score_gateway.py`、`runtime_config.py`、`test_ott_sdk_pinning.py`）——以上文件均不在本轮改动内，是 HEAD 4d5fdd2 已有基线问题（git status 对照：未动文件），本轮不扩范围修，记档待后续轮次处理。
- 全量：6433 passed / 3 failed（421.41 秒；上轮 6420/3，passed +13 为本轮新增与更新的测试）；3 失败节点与上轮完全相同（`test_real_client_boots_without_qml_errors`、`test_every_scenario_passes`、`test_scenarios_are_free_of_qml_noise`，均为既有 QML 旧式信号处理器警告）；`compare_full_run.py` 对基线 `fail_after.txt`（34 节点）比对：新增失败 0，exit 0。
- 文档校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（警告为 skills 缺状态标记旧项；首次跑出 1 错误未复现，后续 3 次均为 0 错误，记为偶发）。
- 截图：before/after 各 3 组 + 标题行裁剪 1 张（`hidden_files/screenshots/adr457/`，脚本 `capture_adr457.py`）；本轮复核目视确认 H6 前后对照成立——改前未选中时标题行无编辑图标，改后重命名/删除图标置灰在位，其余布局一致。

## 环境问题（本轮新发现，验证侧处理，不改产品代码）

- 本轮初次跑 app 场景时 `setup_error: InvalidURL: Invalid port: ':1]'`，步骤 0/0——连上轮通过的 `app-open-library-h10-polish` 场景同样失败，是环境共性问题，不是本场景的错。根因：运行期注入的 `NO_PROXY` 含带方括号的 IPv6 条目（`[::1]`、`[fd8b:4f84:7d32:99::1]`、`[fd8b:4f84:7d32:99::2]`），`httpx 0.28.1` 的 `URLPattern` 解析它时把 `:1]` 当端口抛错；`UpdateChecker.__init__` 里 `httpx.Client()`（无显式 mounts，默认读环境代理）→ `create_adapters` → `bootstrap` 整条启动链随之失败。`NO_PROXY` 去掉方括号条目后 `httpx.Client()` 正常，本轮场景与全量均在该净化环境下跑出。产品代码未动：是否在 `UpdateChecker` 侧容错（如显式 `trust_env` 处理或代理净化）是独立议题，留待后续轮次评估；若运行环境恢复为无方括号的 `NO_PROXY`，本问题自行消失。

## 过程问题（拍摄与探针发现，记档）

- **合成鼠标点击到不了标题行 ToolButton**（场景写法，不改产品）：离屏下 `Driver.click` 点重命名按钮，坐标在视口内（912.5, 278.5 / 窗口 1024×780）、按钮 enabled，但对话框不开；不用 `forceActiveFocus`、直接发 press/release 同样不开；同一探针里 nav 与列表行的合成点击均正常。键盘 Space 激活正常，对话框随即打开。根因未深究（`childAt` 显示点击点最上层有一层不收鼠标的 `QQuickShaderEffectSource`，属干扰项；按钮本体是标准 QQC2 Button，信号链自标题行经右栏、主布局到页面逐级转发均在位）。处理：场景里按钮激活一律用 Space（ADR-442 同款），并记入场景文件说明；真机鼠标点击不受此限。
- **重命名输入框焦点时序**（场景写法，不改产品）：Space 激活后立即断言输入框 `activeFocus` 会失败——对话框入场动画未完，`onOpened` 的 `forceActiveFocus` 还没落点；改 `wait until`（5 秒超时）后通过（ADR-450 同款处理）。`type mode: set` 不聚焦点，但字段此时已聚焦，Return 正常提交。
- **测试文件转义陷阱**（AGENTS.md 已有条目，本轮再中一次）：`muse.edit` 写入含 `code.index("onActiveChanged: {")` 的新文本后，文件里多出一个反斜杠致 `SyntaxError`；改用按行号的 Python 脚本修复并经 `py_compile` 校验。教训：改测试文件后一律先 `py_compile` 再跑测试；含 `{"` 序列的编辑优先走 Python 脚本。
- **截图脚本 bootstrap 后须 pump**（探针同款）：`capture_adr457.py` 初版 bootstrap 后立即点「载文」，导航没落点，`wait 本地文库` 15 秒超时；补 `pump(1000)` + resize 后再点即通过；tab 定位须加 `visible: true` 过滤（隐藏面板同名标题抢 index 0，ADR-456 同款）。

## 遗留

- H3/H4 焦点回落由静态契约测试锁死接线，未进 app 场景（加载结束时序在场景里不可靠复现；InstantSourcePanel / HubActionBar 的 `_maybeRestoreFocus` 与 `_focusIsHomeless` 与 ADR-451 I12 同款实现，行为由静态断言 + 探针抽查覆盖）。
- I15a 字符统计 I/O 仍是 GUI 线程同步（worker 化是后端改动）；I15b 参数输入在操作进行中仍可编辑；I18(b) 上下键无 Shift 加速；`UploadContentCard.maxContentLength` 属性不再被卡片自身使用（页面仍传入），保留为卡片接口未删。（以上均为 ADR-452/455/456 遗留，本轮未动。）
- 载文中心 R4 三遍至此全部收口（盘点 ADR-455 → UI ADR-456 → 交互 ADR-457）；R4 第三遍审计的交互缺口（I1–I20 + 载文中心 H1–H7）中，纯交互接线类已全部收口，只剩下列后端/增强类遗留。下一轮方向待用户定（新主线“布局自己会说话”在客户端的落地范围至此已覆盖开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页 + 载文中心）。
