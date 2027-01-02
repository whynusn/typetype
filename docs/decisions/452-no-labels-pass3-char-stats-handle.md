# ADR-452: “布局自己会说话”新主线——R4 第三遍（字符统计同步进行中守卫 + 上 pane 拖动柄键盘等价）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端设置页字符统计同步区块（settings/CharStatsSyncSection.qml）与打字页主布局（typing/TypingMainLayout.qml、pages/TypingPage.qml 仅一行供给）
> 前置：ADR-437–451（R4 第一遍功能确认、第二遍 UI、第三遍交互 I1–I19 盘点，I1–I14、I16–I19 已收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；审计 `~/workspace/goals/typetype-ott/hidden_files/adr448_interaction_audit.md`。本轮收口审计最后两项 I15 与 I18(b)，I1–I20 至此全部收口。

## 背景

R4 第三遍审计的最后两项此前因体量各成一轮而留待本轮：I15（字符统计同步 15 张卡片零进行中守卫）与 I18(b)（上 pane 高度拖动柄无键盘等价）。两者都是交互接线、不改功能逻辑与文案。

## 改动清单

### I15：字符统计同步 15 张卡片进行中守卫（P2）

`settings/CharStatsSyncSection.qml`：此前 15 张卡 43 个按钮全无进行中守卫，桥接调用全是 GUI 线程同步（文件对话框 + 同步文件 I/O，`CharStatsAdapter` 全部字符统计方法均同步、信号在调用内同步发出，无 worker），操作期间无即时反馈，快速双击 / 双按 Enter 可重复触发导出 / 导入（恢复 / 删除有确认弹窗挡一层，导出 / 导入没有）；重复导入同一快照是加法合并，有重复计数风险。

- 每卡一个进行中标志（15 个 `property bool …Busy: false`，根补 `id: root`——原文件无根 id，文件内无 `root.` 引用、无 `id: root`，与 ZitiSection 的 `root.` 引用风格一致）：按钮禁用 + 行内 20px 固定占位转圈（ADR-451 I14 同款）；调用经 `Qt.callLater` 递延一帧，让禁用态先画出来再进同步调用。
- 清标志不走信号：调用返回即清（成功 / 失败 / 对话框取消三路都在调用返回内收口）。审计建议的“回包两路清”对本区块不适用——对话框取消不发任何信号，信号清会留标志卡死（按钮永久禁用）；而全部调用都是同步的，返回即清与回包清等价，且覆盖取消路。静态测试锁死 `Connections` 段里无标志赋值。
- 覆盖 37 个调桥接按钮（33 卡内 + 4 确认对话框按钮）：导出快照 2、导入快照 2、恢复快照 1 + 确认 1、按日明细传输 4 + 确认 1、按日明细恢复 1 + 确认 1、按日明细删除 1 + 确认 1、区间汇总 2、区间单字榜单 2、区间对比 2、单字历史轨迹 2、导出区间账本 2、导入回执 2、学习分析报告 2、按日趋势 4、今日单字榜单 4；每卡首个按钮行末一个转圈（15 个 `BusyIndicator`，`objectName: <flag>Indicator`）。两处纯本地指纹开关（只翻展示位、不调桥接）与四个「取消」按钮（只关窗）不进守卫。
- 确认对话框按钮与所属卡共用标志；对话框关闭仍在递延调用之外（先关窗，操作一帧后执行；关窗不在 `callLater` 内，不因递延而滞留）。
- 同步调用期间界面仍会冻结（与今天一致，无回归）——把字符统计 I/O 挪进 worker 是后端改动，不属第三遍交互范围，记入遗留（与 ADR-451 I14a 同款处理）。

### I18(b)：上 pane 高度拖动柄键盘等价（P2）

`typing/TypingMainLayout.qml`、`pages/TypingPage.qml`：此前上 pane 高度拖动柄是纯 `MouseArea` 拖动（1px 分隔线 + 10px 热区），键盘用户够不到高度调节；上 pane 本体已在 ADR-449 I18a 去 Tab 停靠，柄是打字页最后一个鼠标独占控件。

- 柄进 Tab 链：`resizeArea.activeFocusOnTab: true`；上 / 下键按一行行高调高度（`root.setUpperPaneHeight`，钳制不变；行高为 0 时退 10px），`event.accepted = true` 不冒泡到页面快捷键；鼠标点柄同步键盘焦点（`onPressed` 内 `resizeArea.forceActiveFocus()`，ADR-449 I4 同款）。
- 焦点环：获焦时在分隔线上叠一条 3px 主色带（`upperPaneResizeFocusRing`，子项溢出绘制，不改布局高度、不推挤上下内容）；颜色由页面以主题主色供给（新增 `focusAccentColor` 输入，页面绑 `Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : "#0078d4"`，缺省 Fluent 蓝；布局本体不直读主题，分隔线回退灰同款约定）。失焦即隐藏，不另加提示文字（R2：布局自明）。
- 打字页只增一行供给（469 → 470 行，预算 480 内，无需调预算）；拖动本体未动（仍是 `MouseArea` 拖动 + `setUpperPaneHeight` 钳制 + `resizingUpperPane` 覆盖层）。

## 决定

1. **I15/I18(b) 按审计建议收口**：每卡进行中标志（禁用 + 转圈 + callLater 递延）与拖动柄键盘等价（进 Tab 链 + 上下键调高度 + 3px 主色焦点环）。
2. **清标志走调用返回，不走信号**：本区块桥接调用全同步，返回即清与回包清等价且覆盖对话框取消路；信号清会留标志卡死。静态测试锁死 `Connections` 段无标志赋值。
3. **字符统计 I/O 不同步 worker 化**：本轮只做交互反馈（禁用 + 转圈 + callLater 递延），同步调用的冻结行为保持与今天一致；worker 化是后端改动，记入遗留。
4. **焦点环颜色走页面供给，不破布局文件不直读主题的约定**：`TypingMainLayout` 新增 `focusAccentColor` 输入，页面以主题主色供给，缺省 Fluent 蓝。
5. **ARCHITECTURE.md 同步本轮两处契约**：`CharStatsSyncSection`（15 卡进行中标志 + 转圈）与 `TypingMainLayout`（`focusAccentColor` 输入 + 拖动柄键盘等价）各一处条款更新；无新增文件，目录结构未变。

## 验证

- 目标测试：新增 `tests/test_qml_no_labels_pass3_char_stats.py` 6 则（根 id 与 objectName、15 标志缺省 false、37 按钮禁用绑定 + 置标志 + callLater 内清标志逐标志计数、转圈 15 个且 20px 占位、确认按钮共卡标志 + 关闭行数、指纹开关与取消按钮不进守卫、Connections 段无标志赋值）与 `tests/test_qml_typing_main_layout_drag.py` 2 则（柄进 Tab 链 + 上下键调高度 + 点柄同步焦点 + 3px 主色焦点环、页面主题主色供给），9 则全部通过；另 `tests/test_qml_pages.py` 与预算测试同步通过（TypingPage 470/480）。
- 场景：新增组件场景 `component-char-stats-sync-busy` 14/14（置标志时两导出按钮失能 + 转圈运转、失能点按无事发生、点按后标志未卡死、全程无新增 QML 噪声）与 app 场景 `app-typing-resize-handle-keyboard` 11/11（柄获焦 + 焦点环可见、Down 高度 200 → 269.78、Up 回到 200、失焦环隐藏；6 条警告均为既有 TypingPage 信号参数 deprecation 旧噪声，与本轮改动无关）。
- 全量测试：6361 passed / 3 failed（310.86s；ADR-451 轮 6353 passed / 3 failed，+8 正好是本轮新增目标测试）。3 个失败节点（`test_real_client_boots_without_qml_errors`、`test_every_scenario_passes`、`test_scenarios_are_free_of_qml_noise`）全在 `fail_after.txt` 基线内（与 ADR-451 轮相同的 3 个节点），新增失败 0。
- 全量场景：41 个，失败 11 个，与 ADR-451 轮 `full_scenarios_adr451.json` 的 11 个同名（新增两场景在套件内同样通过：`component-char-stats-sync-busy` 14/14、`app-typing-resize-handle-keyboard` 11/11）；其余 30 个通过。
- ruff：`ruff check` 全仓 4 错均为既有未动文件（与 ADR-451 轮相同）；本轮改动的测试文件 `ruff check` 与 `ruff format --check` 均通过。
- 截图：`hidden_files/screenshots/adr452/` before+after 各 2 张（设置页导出卡进行中态 / 打字页拖动柄焦点环），目视复核通过。改前：导出卡按钮常态、无转圈；分隔线是 1px 回退灰。改后：导出按钮灰化失能 + 行末出现转圈（蓝色弧线）；分隔线上叠一条 3px 主色带，下 pane 文本光标随之消失（焦点已移到柄上）。before 用改前 HEAD（7d23cc2）worktree 跑同一脚本，`capture_adr452.py`。

## 已知局限与遗留

- I15a 字符统计同步调用仍是 GUI 线程同步 I/O，操作期间界面冻结与今天一致；worker 化是后端改动，留待后续轮次（与 ADR-451 I14a 同款）。
- I15b 进行中标志只覆盖调桥接的按钮；卡内 SpinBox / TextField 参数输入在操作进行中仍可编辑（调用已在 `callLater` 内取值，一帧窗口内改值不影响本次调用）。
- I18(b) 上下键步长为一行行高，无 Shift 加速；从默认 4 行调到上限需多次按键，拖动仍是连续调节的快路。
- R4 第三遍审计 I1–I20 至此全部收口；后续轮次不再有审计遗留缺口，需新盘点或新方向。
