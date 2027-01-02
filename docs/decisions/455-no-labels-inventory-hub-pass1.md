# ADR-455: “布局自己会说话”新主线——载文中心六 tab 盘点 + R4 第一遍（功能确认）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端载文中心（TextLoadHubPage + hub/ 全部子系统 + InstantSourcePanel / WenlaiSourcePanel / AiSourcePanel + 本地文章管理两对话框）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 结论不推翻；ADR-437–454（开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页的 R4 三遍）已全部收口。

## 背景

开源文库四页 + 两下钻弹窗（ADR-437–444）、设置页 / 打字页（ADR-445–452）、导入文本页 / 薄弱字页（ADR-453–454）的 R4 三遍已全部完成。客户端只剩最后一块未盘点的可见表面：**载文中心六 tab**——本地文库 / 开源文库 / 练单器 / 晴发文 / AI 推荐 / 自定义，以及页本体、顶部切换、左栏来源栈、右栏标题行与操作区、本地文章管理两对话框。

本轮是载文中心的**盘点 + R4 第一遍（功能确认）**。只做两件事：

1. 逐条盘点该范围的全部常驻文字，给出每条的处置（见下表）；
2. 确认该范围的功能与三种状态（加载 / 空 / 错）现状无缺口——新测试 `tests/test_qml_no_labels_pass1_inventory_hub.py` 以状态断言（不断言文案）锁死各页的状态机，并把“删 / 改布局表达” verdict 的每条原文钉住（before-state pin），第二遍删文字时逐条把 pin 从“在位”翻成“已删”，不许静默漏删或误删。

本轮**不动任何 UI、不动任何交互**。无界面变化，故无截图；删文字的第二遍按 R5 附删前删后截图对照，before 图在第二遍开始时现取。

## 盘点方法

- 逐文件提取全部 `qsTr`（行号以本轮核对的 HEAD f661d42 为准），逐条读上下文；原始提取见 `~/workspace/goals/typetype-ott/hidden_files/adr455_raw_strings.txt`（93 行，66 处 `qsTr`，归并为 50 条盘点项）。
- 分类按 R2：标语 / 提示文字 / 次要标签；内容本身（数据、状态词、动作按钮、控件选项）不在三类之内，默认保留。
- 例外按 R2：用户必须立刻行动的错误、不可逆确认、法律与许可信息，先问布局能不能顶上，顶不上就改表达方式、不硬删。
- 范围：`src/qml/pages/TextLoadHubPage.qml`（页本体）+ `src/qml/hub/HubSourceSwitcher.qml`（顶部切换）+ `src/qml/hub/HubSourceStack.qml`（左栏六面板）+ `src/qml/hub/HubMainLayout.qml`（主布局，无常驻文字）+ `src/qml/hub/HubRightPanel.qml`（右栏编排，无常驻文字）+ `src/qml/hub/HubHeaderBar.qml`（标题行）+ `src/qml/hub/HubActionBar.qml`（操作区）+ `src/qml/components/InstantSourcePanel.qml`（即时源骨架，无字面文字）+ `src/qml/components/WenlaiSourcePanel.qml`（晴发文）+ `src/qml/components/AiSourcePanel.qml`（AI 推荐）+ `src/qml/hub/HubDeleteArticleDialog.qml` / `src/qml/hub/HubRenameArticleDialog.qml`（本地文章管理两对话框）。
- 不在本轮范围内（已盘点，见括号）：`RepoEntriesPanel`（开源文库 tab 本体，ADR-437 B 节）与 `HubRegistryDiscoveryDialog` / `SubscriptionsDialog` / `HubAddRepoDialog`（ADR-437）、`RepoConfigDialog` / `SourceInfoDialog`（ADR-440）；`TextSourceListPanel` / `SliceSettingsPanel` / `SliceCriteriaPanel` / `TextInfoCard` / `TextLoadPanel` / `HubProgressRestoreDialog`（组件本体，ADR-445/446）——本轮只盘点载文中心向它们传入的 prop 值（标题、空态句）与右栏编排，不重复盘点组件内部文字；`ProfilePage`（个人中心系列已终结于 Phase 133，不再开新 Phase）、`MainNavigation`（导航壳，页面标题即导航项）。

## 盘点表

verdict 含义：**删** = 第二遍直接去掉该文字，布局承接其信息；**改布局表达** = 第二遍删文字、改分组/顺序/字号/间距承接其信息；**例外保留** = R2 例外，保留（第二遍可改表达方式）；**保留** = 内容本身，不在三类文字内。

### H. 载文中心页本体（TextLoadHubPage.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| H1 | 页面标题「载文」 | 标题 | 保留 | 页面导航锚点，同 B6 / U0 |
| H2 | 「已载入：%1」（分段载入成功状态） | 状态反馈 | 保留 | 一次性状态反馈，同 T6 / T32 |
| H3 | 「正在加载条目…」（联邦条目加载中写 statusMessage） | 提示文字 | 删 | 联邦列表加载态由左栏 RepoEntriesPanel 的 BusyIndicator 表达（同 A3 / B15）；删后状态区留空，第二遍截图复核 |
| H4 | 「载入超过 45 秒没回来，可能是网络慢或源没响应。已回到列表，你可以点组头「只刷新这个源」再试」（45 秒联邦超时） | 错误行动项 | 例外保留 | R2 例外：用户必须立刻行动的错误，原因 + 可操作项（「只刷新这个源」）；第二遍可缩短措辞，不硬删 |
| H5 | 「这次没刷到新内容，正在显示上次缓存的旧内容：%1」（单源刷新失败） | 状态反馈 | 保留 | 状态本身，同 B19 |
| H6 | 「订阅添加成功」+ toast「订阅添加成功，正在拉取文本，稍后在开源文库列表里出现」（4 秒） | 瞬时反馈 | 保留 | 动作后的真实反馈，4 秒 toast（HCI H1）；statusMessage 与 toast 同文 |
| H7 | 「已订阅%1」+ toast「已订阅%1，正在拉取文本，稍后在开源文库列表里出现」（4 秒，发现页订阅成功） | 瞬时反馈 | 保留 | 同 H6 |
| H8 | 「自定义文本」（自定义来源无 label 时的回退名） | 内容（标签） | 保留 | 来源名本身，无 label 时的默认名 |

### I. 顶部来源切换（HubSourceSwitcher.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| I1–I6 | 「本地文库」「开源文库」「练单器」「晴发文」「AI 推荐」「自定义」（六 SegmentedItem，图标 + 文字） | tab 名 | 保留 | tab 名即内容锚点，图标 + 文字共同标识来源；同 B6 |

### J. 左栏来源栈（HubSourceStack.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| J1 | 「文章」（本地文库面板标题） | 标题 | 保留 | 列表锚点，同 B6 |
| J2 | 「暂无本地文章」（本地空态） | 空态（短句） | 保留 | 状态锚点本身，无冗余解释句；同 B18 |
| J3 | 「导入文本」（「+」按钮悬停提示） | 悬停提示 | 保留 | 图标按钮无文字，悬停提示是其唯一名称；按需出现、不占版面，同 B12 |
| J4 | 「词库」（练单器面板标题） | 标题 | 保留 | 同 J1 |
| J5 | 「暂无练单器词库」（练单器空态） | 空态（短句） | 保留 | 同 J2 |

### K. 右栏操作区（HubActionBar.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| K1 | 「正在载入文本，请稍候…」（loadHint 联邦载入分支） | 提示文字 | 删 | 同行 BusyIndicator + 「已等 N 秒」已表达载入进行中（HCI H11 H-20）；第二遍悬停层改只在 loadHint 非空时出现（现为 `visible: !loadButton.enabled`，loadHint 为空时悬停提示须隐藏，不留空 tooltip） |
| K2 | 「正在加载条目，请稍候」（loadHint 来源加载分支） | 提示文字 | 删 | 左栏列表头 BusyIndicator 已表达加载态（同 B15）；删后状态区留空，第二遍截图复核 |
| K3 | 「先在左侧输入框里输入或粘贴文本，再点「载入跟打」。」（loadHint custom 未输入分支） | 提示文字 | 改布局表达 | 未选中态由左栏输入框为空 + 右栏信息卡缺席 + 按钮置灰共同表达；删两句，第二遍截图复核（R5） |
| K4 | 「先在左侧列表里点一条文本，再点「载入跟打」。」（loadHint 未选中分支） | 提示文字 | 改布局表达 | 同 K3：未选中态由左栏无高亮行 + 右栏信息卡缺席 + 按钮置灰共同表达；删两句，第二遍截图复核（R5） |
| K5 | 「双击条目可直接载入」（仅开源文库已选中时出现） | 提示文字 | 删 | 与 B13 同句的第二处实例（B13 在 RepoEntriesPanel，ADR-438 已删）；双击行为由交互本身 + 选中高亮表达 |
| K6 | 「已等 %1 秒」（联邦载入等待计时） | 内容（计数） | 保留 | 实时数据本身（HCI H11 H-20） |
| K7 | 「复制」（错误文案旁按钮悬停提示） | 悬停提示 | 保留 | 图标按钮唯一名称，同 J3 / B12 |
| K8 | 「刷新」「继续上次进度」「载入跟打」 | 动作 | 保留 | 按钮文案即动作 |

### L. 右栏标题行（HubHeaderBar.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| L1 | 「重命名」（图标按钮悬停提示） | 悬停提示 | 保留 | 图标按钮唯一名称，同 J3 |
| L2 | 「删除」（图标按钮悬停提示） | 悬停提示 | 保留 | 同 L1 |

### M. 晴发文面板（WenlaiSourcePanel.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| M1 | 「晴发文」 | 标题 | 保留 | 面板锚点，同 B6 |
| M2 | 「每次从晴发文随机获取一篇文章，分段连载，即点即打。」（面板描述） | 提示文字 | 删 | 标题 + 「随机一篇」按钮 + 分段模式配置行已说明来源行为；「分段连载」由分段模式行承接 |
| M3 | 「随机一篇」 | 动作 | 保留 | 按钮文案即动作 |
| M4a | 「已登录：%1」 | 状态 | 保留 | 状态本身 |
| M4b | 「未登录（部分书库受限）」 | 状态（括号内是后果提示） | 改布局表达 | 缩为「未登录」，受限由锁形图标表达；「去登录」按钮不变；第二遍复核 |
| M5 | 「账号设置」/「去登录」 | 动作 | 保留 | 按钮文案即动作 |
| M6 | 「长度」「难度」「分类」「分段模式」（配置摘要卡字段标签） | 字段标签 | 保留 | 定义列表的键，值（「默认」「全部」等）离开标签无法理解；是内容本身，不是次要标签 |
| M7 | 「默认」「全部」「自动分段」「手动分段」（配置值） | 内容（值） | 保留 | 数据本身 |
| M8 | 「修改配置」 | 动作 | 保留 | 按钮文案即动作 |

### N. AI 推荐面板（AiSourcePanel.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| N1 | 「AI 推荐」 | 标题 | 保留 | 面板锚点，同 B6 |
| N2 | 「由大模型即时生成一篇练习文本。」（面板描述） | 提示文字 | 删 | 标题 + 「生成一篇」按钮 + 模型 / 长度上限配置卡已说明来源行为；同 M2 |
| N3 | 「生成一篇」 | 动作 | 保留 | 按钮文案即动作 |
| N4 | 「尚未配置 API Key」（未配置态短句） | 空态（短句） | 保留 | 状态锚点本身 + 「去配置」按钮；同 B18 |
| N5 | 「去配置」 | 动作 | 保留 | 按钮文案即动作 |
| N6 | 「模型」「长度上限」（配置摘要卡字段标签） | 字段标签 | 保留 | 同 M6 |
| N7 | 「默认」（配置值） | 内容（值） | 保留 | 数据本身 |
| N8 | 「修改配置」 | 动作 | 保留 | 按钮文案即动作 |

### P. 本地文章管理两对话框（HubDeleteArticleDialog.qml / HubRenameArticleDialog.qml）

| # | 文字（原文） | 类别 | verdict | 理由 / 第二遍做法 |
|---|---|---|---|---|
| P1 | 「确认删除」（对话框标题） | 标题 | 保留 | 对话框锚点 |
| P2 | 「确定要删除文章「%1」吗？此操作不可撤销。」 | 不可逆确认 | 例外保留 | R2 例外：不可逆操作前的确认文案保留 |
| P3 | 「重命名」（对话框标题） | 标题 | 保留 | 对话框锚点 |
| P4 | 「新名称：」（输入框前标签） | 次要标签 | 改布局表达 | 删标签；对话框标题「重命名」+ 预填现名的输入框自明；第二遍复核 |

### 盘点小结

- 载文中心常驻文字共 50 条：**删 6 条**（H3、K1、K2、K5、M2、N2）、**改布局表达 4 条**（K3、K4、M4b、P4）、**例外保留 2 条**（H4、P2）、其余**保留**（内容、状态词、动作按钮、控件选项、悬停提示、字段标签）。
- 删 / 改合计 10 条，是第二遍的工作量；例外保留的 2 条第二遍只改表达方式、不硬删。
- `HubMainLayout.qml` / `HubRightPanel.qml` / `InstantSourcePanel.qml` 三文件无字面常驻文字（纯布局编排 / 属性转发 / prop 供给），盘点确认无遗漏。
- 至此客户端全部可见页面盘点收口：开源文库四页 + 两下钻弹窗（ADR-437–444）+ 设置页 / 打字页（ADR-445–452）+ 导入文本页 / 薄弱字页（ADR-453–454）+ 载文中心六 tab（本轮）。

## 决定

1. **盘点表即第二遍的工作清单**：10 条删 / 改按表执行，逐条在测试 pin 里消项；例外保留 2 条不硬删。
2. **R4 第一遍只确认功能**：本轮不改 QML、不改交互；新测试锁死载文中心的状态机（加载 / 空 / 错 / 焦点条件）与盘点 pin，基线绿。
3. **约束——HCI H4 S-04 不推翻**：K1–K4 的删 / 改受 H4「按钮置灰时未就绪原因必须可感知」约束。K1 的承接点是同行 BusyIndicator + 「已等 N 秒」；K2 的承接点是左栏列表头 BusyIndicator；K3/K4 的承接点是左栏未选中态 + 右栏信息卡缺席 + 按钮置灰。第二遍删后必须用删前删后截图复核（R5）：复核发现原因不再可感知，判回例外保留，不硬删。
4. **第二遍（下一轮）**：按 R4 只动 UI——删 6 条文字 + 4 条改布局表达，每删一条更新测试 pin，附删前删后截图对照（before 图在第二遍开始时现取）；第三遍再做交互（焦点顺序、键盘可达、反馈时序）。第二遍另须处理 K1 遗留：loadHint 为空时禁用按钮上的悬停层须隐藏，不留空 tooltip。

## R4 第一遍功能确认

逐项核对（行号以 HEAD f661d42 为准，状态机由新测试锁死）：

- **加载态**：六来源加载标志各挂各的 BusyIndicator——本地 `bridge.localArticleLoading`（HubSourceStack.qml:107）、练单器 `bridge.trainerLoading`（:153）、开源文库 `bridge.federatedEntriesLoading`（:129）、晴发文 `appBridge.wenlaiLoading`、AI `appBridge.aiTextLoading`、联邦载文 `federatedContentLoading`（HubActionBar BusyIndicator + 1 秒等待计时）；自定义是本地输入，无加载态。各 `loading` 守卫均含 `currentSource === <key>`，切源不串扰。
- **空态**：本地 / 练单器空态句由 HubSourceStack 以 `emptyText` prop 传入 TextSourceListPanel（J2/J5）；开源文库空态在 RepoEntriesPanel（ADR-437 B17，已收口）；晴发文 / AI 无列表，AI 未配置态由 `hasAiApiKey` 分支展示引导（N4 + 「去配置」）；自定义空态即空输入框（K3 分支）。
- **错态**：三列表错误经 `errorText` prop 喂给对应面板（`localListError` / `trainerListError` / `reposEntriesError`），即时源错误经 `setWenlaiError` / `setAiError` 写面板 `errorText`（再次发起时先清错）；页级 `errorMessage` / `statusMessage` 在右栏操作区显示，错误优先于 loadHint、loadHint 优先于状态（HubActionBar.qml 状态文案三元）；联邦载文 45 秒单发超时（HubLoadDispatcher.qml:135 `interval: 45000`，与后端 `RegistryAdapter._ENTRIES_REFRESH_TIMEOUT_S = 45` 对齐），超时只发信号、页面接线清 busy 并写 H4 错误。
- **就绪判定**：`readyForLoad = hubLoadDispatcher.canLoad() && !currentSourceLoading() && !validationMessage`（TextLoadHubPage.qml），「载入跟打」按钮的 `highlighted` 与 `enabled` 同取该值；继续按钮只在 `supportsProgress && canContinue` 时出现；刷新按钮加载中禁用（`enabled: !currentSourceLoading`），开源文库 tab 右栏不重复刷新按钮（左栏自带）。
- **键盘可达**：12 个盘点文件均无 `focusPolicy: NoFocus`，标题框 / 搜索框 / 列表 / 按钮默认进 Tab 链（TextSourceListPanel 的列表键盘导航见 ADR-449 I11，已收口）；重命名对话框打开时字段预填现名 + 全选 + `forceActiveFocus()`；第三遍再逐项核对焦点顺序。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass1_inventory_hub.py`：**26 passed**（15 则状态机断言 + 10 则盘点 pin 在位 + 1 则 pin 计数断言）。
- `ruff check` 与 `ruff format --check`（新测试文件）全过（format 初版一处换行，已修）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（本轮，`full_run_adr455.txt`）：**6392 passed / 26 failed / 3 errors**（172.52s；上轮 6392/3，passed 持平的原因见下），新增失败 0。
- docs 校验 `scripts/verify-framework.sh` 通过（13 通过 / 14 警告 / 0 错误，警告为 skills 缺状态标记旧项）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr455.txt`）：**6392 passed / 26 failed / 3 errors**（172.52s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 失败/错误节点 29 个，**全部在基线 34 节点之内，新增失败 0**（按节点 id 归一化比对，与 outcome 种类的 ERROR/FAILED 翻转无关）。
  - passed 持平（6392）的原因：本轮新增 26 则测试全部通过（+26），但 26 个基线内的环境抖动节点本轮失败（上轮只失败 3 个）——其中 update_checker 18 个（httpx InvalidURL / 代理相关网络测试）、ui_probe 4 个、其余 7 个（builtin_default_source 3、container_adapters 2、ott_rule_interpreter 2）；二者相抵。失败集逐项核对均为基线内已知环境性失败，与本轮改动无关（本轮只加静态测试 + ADR 文档，未动任何 QML / Python 源码）。
  - 唯一“新增”条目是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 由基线的 ERROR 变为 FAILED——同一测试、同一环境根因（16 个 app 场景装配失败 `InvalidURL: Invalid port: ':1]'`），ADR-437 轮已有相同记录，不计入新增。
  - 基线中另 5 个 ui_probe 节点（`test_app_scenarios_are_sandboxed` / `test_scenario_subprocess_env_is_sandboxed` / `test_no_unexpected_warnings` / `test_scenario_engine_reports_failures_selfcheck` / `test_scenarios_are_free_of_qml_noise`）本轮通过，属环境抖动（与 ADR-437/438 轮同款）。

## 遗留

- I15a 字符统计 I/O 仍是 GUI 线程同步（worker 化是后端改动）；I15b 参数输入进行中仍可编辑；I18(b) 上下键无 Shift 加速（ADR-453/454 同款遗留）。
- `UploadContentCard.maxContentLength` 属性 ADR-454 后不再被卡片自身使用（页面仍传入），保留为卡片接口未删（同款遗留）。
- 第二遍（ADR-456 候选）：删 6 条 + 改 4 条 + K1 悬停层空 tooltip 处理 + 删前删后截图对照。
