# ADR-627: “布局自己会说话”重扫盘点 R4 第二遍（删 Z2/Z3、删 Z1/Z4 后半句）+ 第三遍合并收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：ADR-626 盘点表 Z1–Z4（趋势图空态、文本信息卡折叠提示、输入区占位、订阅成功信任引导 toast）；Z5–Z13 例外保留 / 保留一字未动
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-626（重扫盘点 + R4 第一遍，盘点表 Z1–Z15）

## 背景

ADR-626 把此前盘点口径漏掉的三块（hub/ 处理器 toast、打字页遗漏组件、趋势图空态）盘点完毕：漏网 15 条，删 2 条（Z2、Z3）、删后半句 2 条（Z1、Z4）、例外保留 4 条（Z5–Z8）、保留 5 条（Z9–Z13），并以 `tests/test_qml_no_labels_pass1_inventory_rescan.py` 的 before-state pin 把 4 条原文钉住在位。本轮按 ADR-626 决定 3 执行 R4 第二遍：只动 UI，逐条删文字、翻 pin、附删前删后截图对照。

## 改动

只动 UI（R4 第二遍），不改功能、不改交互：

### Z1：趋势图空态只删后半句

`src/qml/profile/ProfileTrendChart.qml:1774`：EmptyState 文案由 `qsTr("暂无趋势数据，多打几局后自动生成")` 改为 `qsTr("暂无趋势数据")`。前半句是空态本身，保留；后半句是指令性提示，删。空态样式（居中 + `textSecondaryColor`）与可见条件（`visible:!parent.hasData`）一字不动。

### Z2：文本信息卡折叠提示整句删

`src/qml/typing/TextInfoCard.qml`：删掉折叠提示 `Text` 整项（`typography: Typography.Caption` + `textSecondaryColor` + `text: qsTr("点击展开查看全文")` + `visible:!root._expanded && root.content.length > 0`，含注释行）。展开 affordance 由三重布局承接（见截图复核）：chevron 图标（折叠下箭头 / 展开上箭头）+ 整卡 `MouseArea`（`PointingHandCursor`）+ 键盘 Enter/Space 翻页与 2px 焦点环（ADR-449 I4）。折叠态卡高仍为 `Layout.preferredHeight: 80`，标题行位置不动，无重叠、无裁剪。

附带：展开内容区 `Rectangle` 加 `objectName: "textInfoContent"`（一处命名，无行为变化）——删提示后，`app-typing-keyboard-nav` 场景原先断言“提示不可见”的步骤失去锚点，改走本节点断言“展开内容可见”；命名关键交互节点靠 objectName 稳定指认是本项目既定惯例（`typingInput` / `customTextInput` 同款）。

### Z3：输入区占位整句删

`src/qml/typing/LowerPane.qml:71-72`：删掉 `placeholderText: qsTr("请输入内容...")`，连同随之无意义的 `placeholderTextColor` 一并去掉（占位色只为占位文字服务，无占位即无作用；ADR-446 的 T9/T12 占位删是同款处理，当时无占位色行）。输入区是唯一可编辑区，获焦光标 + 上屏区待跟打文本已自明；1024px 下空输入区复核见截图对照（ADR-626 要求的前提条件成立，无需改回“改布局表达”）。

### Z4：订阅成功信任引导 toast 只删后半句

`src/qml/hub/HubActivationHandler.qml:129`：toast 文案由 `qsTr("已订阅%1。脚本类文本源需你确认信任后才启用。")` 改为 `qsTr("已订阅%1。")`。前半句是成功反馈，保留；后半句是信任引导说明，删。两动作按钮（「去确认信任」/「稍后在「我的订阅」里确认」）与 Warning 级、4 秒时序一字不动；截图复核 toast 上两按钮一眼可辨（ADR-626 要求的前提条件成立，无需改回“改布局表达”）。

## 第三遍合并收口

ADR-626 决定 3 要求第三遍再做交互（焦点顺序、键盘可达、反馈时序）。评估结论：**合并**，理由：

- Z1 空态无可聚焦控件，删后半句不改任何交互；空态可见条件未动。
- Z2 键盘翻页（Enter/Space）与 2px 焦点环由 ADR-449 I4 锁死，本轮目标测试仍过；删提示行不改焦点顺序，卡片仍在 Tab 链上。
- Z3 占位删不改输入区焦点行为，获焦光标仍在；`readOnly` 绑定与输入区对象名一字未动。
- Z4 toast 时序（4 秒）与两动作接线一字未动；动作信号 `confirmTrustRequested` / `viewSubscriptionsRequested` 仍在。
- 第三遍剩下的只是截图复核与焦点链确认，本轮已做完（见下）。

合并后重扫三块的 R4 三遍全部收口，不再为“只剩复核”的第三遍另开一轮。Z5–Z8 例外保留不硬删、Z9–Z13 保留，均不在本轮范围内。

## 本轮发现：趋势图空态在真实数据路径下不可达

截图取证时发现：新鲜沙箱（无打字历史）下趋势图 EmptyState 根本不渲染——自然态 `hasData` 为真、空态 `visible` 为假（脚本打印核实）。根因在数据层，不在 QML：

- `typingHistoryDailyTrend`（`bridge.py:4326` → `typing_history_gateway.get_daily_trend`）恒返回最近 30 天、逐日零填的定长列表（无记录的日期也出项，`chars: 0`）；小时 / 周 / 月三路同款定长零填（24 / N 条）。
- `trendChart.hasData` 定义为 `displayData && displayData.length > 0`（`ProfileTrendChart.qml:454`），故恒真；EmptyState 的 `visible:!parent.hasData` 恒假。
- 换言之 Z1 的空态句是**当前不可达的死文案**：只有 `trendData` 本身为空（桥接未就绪时返回 `[]` 的一瞬）才可能闪现，正常使用中永不出现。

处理：本轮不改 `hasData` 语义——那是功能性改动（“无数据”应指“区间内无场次”而非“列表非空”），超出 R4 第二遍“只动 UI”的范围，需另立项做 R4 第一遍功能确认。Z1 的删后半句仍按 ADR-626 verdict 执行（文案在代码体里，若数据路径将来产出空列表即按短句显示）。截图侧用显示定格取证：把 `trendChart.displayData` 置 `[]`（只改展示属性，进程随后退出，不影响任何持久状态），走真实 `visible:!parent.hasData` 绑定渲染空态；自然态另存一张 `profile-trend-natural-1280.png` 取证（空网格 + 坐标轴、无空态文字）。后续候选：把 `hasData` 改为“区间内有场次”（如 `displayData.some(d => d.sessions > 0)`），让空态在无历史时真正出现。

## 测试更新

1. **清单 pin 翻面**（ADR-626 决定 1）：`tests/test_qml_no_labels_pass1_inventory_rescan.py`——`BEFORE_PINS` 改为 `REMOVED_PINS`，参数化测试改为 `test_inventory_pin_removed`（4 条原文各断言 `not in code`），计数测试同步改名；模块 docstring 同步改写（第二遍已完成）。
2. **状态机测试同步翻面**：同文件——趋势图测试断言短句在位 + 全句不在位；信息卡测试删掉折叠提示可见条件断言、改断言提示句不在位（chevron / MouseArea / 键盘翻页断言不动）；输入区测试删掉占位断言、改断言 `placeholderText` 全词不在位（`readOnly` 绑定断言不动）；信任 toast 测试加断言短句 `qsTr("已订阅%1。")` 在位 + 后半句不在位。保留 pin（Z5–Z13，13 则）一字未动。
3. **处理器组件测试同步**：`tests/test_qml_hub_activation_handler.py:166`——信任引导 toast 断言由全句改为短句 `qsTr("已订阅%1。")`。
4. **场景同步**（全量首遍抓出的 1 处新增失败）：`tools/ui_probe/scenarios/app_typing_keyboard_nav.yaml`——Space 展开后原断言“折叠提示不可见”（`text_equals: "点击展开查看全文"`），删提示后节点不存在，改为断言展开内容区 `textInfoContent` 可见（`objectName` 定位，场景描述同步去掉“展开后提示消失”）；场景单跑 31/31 步、0 错误 / 0 警告 / 0 绑定环。
5. 其余测试零改动：`tests/test_qml_profile_trend_chart.py:96` 与 Phase 100–103 趋势测试只断言「暂无趋势数据」子串，删后半句后仍过；全仓再无四条原文的残留引用（`grep` 核实，仅本轮有意的“已删”断言）。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr627/capture_adr627.py`，新鲜沙箱 HOME，只播种内置离线仓库（file://，`trust_state` 预置 pending），不走网络。before 用改前 HEAD `d7cf912` 跑同一脚本，after 用当前检出跑；before/after 各 10 张同名对照：

- `typing-1280.png` / `typing-1024.png`：打字页全窗 1280×1200 与 1024×1200。
- `typing-input-crop-1280.png`：以 typingInput 对象为锚的输入区裁剪。
- `hub-local-selected.png`：载文中心本地文库 tab，选中 builtin_demo，右栏信息卡折叠态。
- `hub-infocard-crop-1280.png`：以 textInfoCard 对象为锚的卡片裁剪。
- `profile-trend-1280.png` / `profile-trend-crop-1280.png`：趋势图空态（显示定格渲染）全窗与裁剪。
- `profile-trend-natural-1280.png`：同窗自然态取证（空网格、无空态文字，见“本轮发现”）。
- `hub-trust-toast.png` / `hub-trust-toast-crop-1280.png`：信任引导 toast 全窗与裁剪（显示定格触发，ADR-456 H3 同款做法；pending 查表读真实 `getRepos()` 缓存，toast 本体由生产代码渲染）。

目视复核通过：改前输入区「请输入内容...」占位、信息卡「点击展开查看全文」、趋势空态「暂无趋势数据，多打几局后自动生成」、toast「已订阅 TypeType 内置文本源。脚本类文本源需你确认信任后才启用。」；改后输入区只剩获焦光标（1280 与 1024 下均一眼可辨是输入区：上屏区待跟打文本 + 统计 pills + 空输入区位置自明）、信息卡只剩标题行 + chevron（折叠态一眼可辨可展开）、趋势空态只剩「暂无趋势数据」、toast 只剩「已订阅 TypeType 内置文本源。」且两动作按钮一眼可辨；两版 QML 消息均为 0 条。离屏截图里个别 CJK 字形呈方框为已知离屏渲染 artifact（字体子集缺字），两版同款，不影响文案对照。

## 决定

1. **Z1–Z4 按盘点表执行完毕**：4 条删全部落地，pin 已翻面；Z5–Z13 未动；重扫盘点表无遗留删项。
2. **第三遍与第二遍合并收口**：重扫三块的 R4 三遍全部完成，不再另开 ADR-628。
3. **后续候选（不进本轮）**：趋势图 `hasData` 语义——`displayData` 定长零填导致空态不可达；是否改为“区间内有场次”需另立项做 R4 第一遍功能确认。
4. **ARCHITECTURE.md 本轮不同步**：只删四处文案、未增删文件、未改目录结构与函数归属；与 ADR-437/445/453/474 同款处理。
5. **CHANGELOG**：Unreleased Fixed 追加一行（Z1–Z4 四处删文字）。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass1_inventory_rescan.py` + `tests/test_qml_hub_activation_handler.py` + `tests/test_qml_profile_trend_chart.py`：**40 passed**。
- `ruff check` 全仓通过；`ruff format --check` 通过（两处 Python 测试文件；QML 不走 ruff）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对：**两遍均为 11166 passed / 0 failed / 1 warning**（上轮 11166/0，总数持平；唯一 warning 为既有 tarfile DeprecationWarning，与上轮相同、与改动无关）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）；tools/ 4258 句仍 99%（缺失仍 0，剩 1 未走完弧 525->539，ADR-624 已证不可达）。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-626 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（四处删文字），截图对照见上；无功能、无交互变化。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr627_full_run.log`）：**11166 passed / 0 failed / 1 warning**（上轮 11166/0，总数持平）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 全量第二遍（`--source=tools,scripts`，`hidden_files/coverage_adr627_tools_full_run.log`）：同样 **11166 passed / 0 failed / 1 warning**；`compare_full_run.py` 新增失败 0。
- 结论：新增失败 0，可提交。

## 已知局限

- Z1 空态在真实数据路径下不可达（见“本轮发现”）：`get_daily_trend` 等恒返回定长零填列表，`hasData` 恒真；截图用显示定格渲染真实 EmptyState，自然态另存取证。`hasData` 语义修正是后续候选，不在本轮范围内。
- Z3 占位删的前提“输入区获焦光标 + 上屏区文本已自明”已由 1024px 截图复核成立；若用户在自己电脑上觉得空输入区难辨认，可改回“改布局表达”（输入区加弱底色 / 聚焦描边），不硬删。
- Z4 信任引导 toast 删后半句的前提“两动作按钮已表达去向与可缓办”已由截图复核成立；按钮在 4 秒内一眼可辨。
- 本轮盘点只覆盖 QML 字面量（`qsTr` / `placeholderText` / `text:`）；Python 侧拼出的通知文案（如桥接层动态 toast）不在本次口径内，若后续发现再立项。
