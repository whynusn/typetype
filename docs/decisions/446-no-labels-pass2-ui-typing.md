# ADR-446: “布局自己会说话”新主线——R4 第二遍（打字页：删 9 条文字 + 1 条改布局表达）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端打字页（TextLoadPanel、TextSourceListPanel、SliceCriteriaPanel、SliceStatusBar、AiLoadingBar）
> 前置：ADR-445（设置页 / 打字页盘点表 + R4 第一遍功能确认）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

ADR-445 盘点了设置页 / 打字页 94 条常驻文字，定下 53 条删 / 改（删 38、改布局表达 15）。本轮是 R4 第二遍（只动 UI），先做打字页 10 条（删 9、改布局表达 1），每删一条消一项测试 pin，附删前删后截图对照（before 图本轮开始时现取，见 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr446/`，before/after 各 7 张）。设置页 43 条留待下一轮（同一 R4 第二遍的后半部分），不与本轮混在一个提交里。

## 改动清单（逐条对照 ADR-445 盘点表 T 节）

| # | 改动 | 布局如何承接 |
|---|---|---|
| T7 | 删自定义文本面板「文本内容」标签（TextLoadPanel.qml） | 面板本身就在「自定义」tab 内，空文本框 + 右侧「乱序」按钮自明 |
| T9 | 删自定义文本 placeholder「在此输入或粘贴文本...」 | 同上；空文本框在自定义 tab 内自明（A4 同款） |
| T12 | 删列表搜索框 placeholder「搜索...」 | 搜索框在列表顶、带放大镜位，空框自明（A4/B8 同款） |
| T15 | 删列表「加载中...」居中文本（TextSourceListPanel.qml） | 标题行 BusyIndicator 已在位（加载时转圈）；空态行改为只在非加载时显示空文本（`visible` 加 `!root.loading`） |
| T17 | 删达标区引导句「每段达标后自动跳转下一段，达标条件与未达标行为如下：」 | 下方推进模式下拉 + 阈值行 + 未达标下拉即结构 |
| T23 | 删状态栏默认副文本「分段模式下的成绩仅本地记录，不提交排行榜」（SliceStatusBar.qml） | 排行榜已随服务端移除（ADR-013），该句是 vestigial；副行改为只在 `secondaryText` 非空时出现（`visible: root.secondaryText.length > 0`），平时只留当前段状态 |
| T28 | 删 AI 加载条「AI 正在生成文本」（AiLoadingBar.qml） | BusyIndicator 已在位（加载时转圈）；条内只剩转圈 |
| T33a | 删「推进模式」组标签 | 下拉选项（顺序下一段 / 随机下一段）自明（B9 同款） |
| T33b | 删「达标条件」组标签 | 下方四行阈值（击键 / 速度 / 键准 / 连达标）自明（B9 同款） |
| T19 | 删合格句「击键、速度、键准均达标且无错字算一次合格」，改布局表达 | 「无错字」收进「连达标」行旁短标记（Caption、次要色）：「连达标 ≥ 1 次 无错字」；「未达标/有错字」下拉行在下一行呼应同一规则 |

例外保留 3 条（T14 列表错误行 +「重试」、T21 七条校验句、T31「AI 文本生成失败」通知标题）本轮不动，只字未改。

## 附带改动

- 3 条 ui_probe 场景的自定义 tab 落点锚点由「文本内容」文本改为 `customTextInput` 对象本身（`app_slice_progression`、`app_text_hub_sources`、`app_typing_shortcuts`）：T7 删后文本锚点不存在，输入区对象是更稳定的锚点（objectName 早已是验收锚点）。
- 状态栏达标条件汇总文案（`get_slice_criteria_text`）**未改**：它是四项数值阈值的紧凑汇总，之前也不含「无错字」；「无错字」规则由配置面板的「连达标」行短标记 + 「未达标/有错字」行共同承载，信息无丢失。改后端文案会动已钉住的测试格式（`test_typing_adapter.py`），不在 UI 遍的范围内。

## 截图脚本过程问题（已修，记下来供后轮参考）

删前截图脚本 `capture_adr446.py` 在三轮调试里踩了三个坑，都已修并记进脚本头：

1. **F2 只在跟打页激活时生效**：先点「载文」导航再按 F2，`currentSource` 仍是 local，载入的是本地选中项（实测载入了 `builtin_demo` 6 字、charNum 0/6）；必须从跟打页按 F2，或直接点 Segmented 切 tab。本脚本改走「载文」导航（本地 tab 默认）→ 点「自定义」切 tab，不再用 F2。
2. **「开启」有两个同名复选框**：分片开关（SliceSettingsPanel）在前、达标条件开关（SliceCriteriaPanel）在后；按文本点会误关分片开关（实测关后载入走全文、sliceMode 不生效）。达标开关须按对象序取第 2 个直接置 `checked`。
3. **页面滚过后 Segmented 点击落空**：`Driver.click` 会对目标调 `scroll_into_view`，页面 Flickable 一旦 `contentY` 非 0（如点「载入跟打」时把页面滚下去），后续 Segmented 点击的合成鼠标事件落不到 tab 上（实测 contentY=110 时点「本地文库」无效，currentSource 不变）。本脚本绝不滚页面；达标区下半截改用窗口加高（1280x1150）收入视野。

## 决定

1. **打字页 10 条全清**：删 9（T7、T9、T12、T15、T17、T23、T28、T33a、T33b）+ 改布局表达 1（T19）；例外保留 3 条未动。
2. **设置页 43 条留待下一轮**：同一 R4 第二遍的后半部分，另起 ADR-447，不与本轮混提交。
3. **ARCHITECTURE.md 本轮不同步**：本轮未改任何源码结构与目录，只动 5 个 QML 文件的表现层文案；与 ADR-438/441 同款处理。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass1_inventory_settings_typing.py` + `tests/test_qml_slice_status_bar.py` + `tests/test_qml_typing_status_bars.py` + `tests/test_typing_adapter.py`：**95 passed**（盘点 pin 43 则在位 + 10 则消项 + 1 则计数 + 状态机断言；其余三文件未动）。
- `ruff check` 与 `ruff format --check`（新测试文件）全过。
- ui_probe（`tests/ui_probe/`）：**19 passed / 3 failed**，失败节点与 ADR-445 基线一致（见下）。3 条被改锚点的场景单跑核实：`app_slice_progression` 18/19（仅「分片模式已生效」的 `no_new_messages` 断言被既有弃用警告绊住，见下）、`app_text_hub_sources` 14/16、`app_typing_shortcuts` 11/12；被改的落点步骤（「落在自定义页签」「自定义：文本输入区在位且可编辑」）全部通过，失败全是 `no_new_messages` 步骤撞上既有 `Parameter "…" is not declared` 弃用警告（TextLoadHubPage.qml:355/546/560、HubMainLayout.qml:146、TypingPage.qml:95/149/202/203/257/291/295），与本轮改动无关。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（本轮，`full_run_adr446.txt`）：**6299 passed / 3 failed**（294.12s），passed 数与 ADR-445 轮完全相同；新增失败 0（见下“基线比对”）。
- 截图：删前删后对照 7 组（before/after 各 7 张，`hidden_files/screenshots/adr446/`，脚本 `capture_adr446.py`）。逐组复核通过：hub-local（搜索框 placeholder 消失，列表不变）、hub-list-loading（居中「加载中...」消失，只剩标题行转圈）、hub-custom（「文本内容」标签与 placeholder 消失，输入框 +「乱序」按钮自明）、hub-criteria（引导句与两组标签消失，下拉 + 阈值行自明）、hub-criteria-lower（合格句消失，「连达标 ≥ 1 次 无错字」短标记在位）、typing-slice-status（状态栏副行消失，只留「载文模式：第 1/4 段」+ 达标条件 + 达标次数）、typing-ai-loading（「AI 正在生成文本」消失，只剩转圈）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr446.txt`）：**6299 passed / 3 failed**。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 3 个失败节点全部在基线内：`tests/ui_probe/test_app_run.py::test_real_client_boots_without_qml_errors`、`tests/ui_probe/test_scenario.py::test_every_scenario_passes`、`tests/ui_probe/test_scenario.py::test_scenarios_are_free_of_qml_noise`——与 ADR-437/445 同款情形，基线里是 ERROR、本轮是 FAILED，同一测试、同一环境根因（真机离屏场景的 QML 噪声：`Parameter "…" is not declared` 弃用警告），与本轮改动无关（本轮只删 QML 文案、改布局表达，未动任何 Python 逻辑；场景套件 24 passed / 10 failed，与 ADR-445 轮逐数相同）。
  - 基线另 31 个节点本轮未复现——其中 update_checker 18 则与 5 个 ui_probe 节点是清掉 `no_proxy`/`NO_PROXY` 后环境恢复（ADR-444 已定位的根因），其余环境抖动。
- **结论：新增失败 0，可提交。**
