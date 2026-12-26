# ADR-458: “布局自己会说话”新主线——R4 第三遍剩余遗留收口（I15b 参数输入禁用 + I18(b) Shift 加速 + 内容卡死属性清理）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端设置页字符统计同步区块（settings/CharStatsSyncSection.qml）、打字页主布局（typing/TypingMainLayout.qml，仅拖动柄两处按键处理）、导入文本内容卡（upload/UploadContentCard.qml）与页面传入（pages/UploadTextPage.qml，仅删一行传入）
> 前置：ADR-437–457（R4 三遍：开源文库四页 + 两下钻弹窗、设置页 / 打字页、导入文本页 / 薄弱字页、载文中心全部收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。本轮收口 ADR-452/453/455/456/457 一路留下的最后四项遗留：I15b、I18(b) Shift 加速、UploadContentCard 死属性；I15a（字符统计 I/O worker 化）仍是后端改动，留待后续轮次。

## 背景

R4 第三遍审计 I1–I20 已在 ADR-452 收口，但三项子遗留因体量或性质留待后续轮次：

- **I15b**：ADR-452 给 15 张卡加了进行中标志（按钮禁用 + 转圈），但卡内 25 个参数输入（SpinBox / TextField）在操作进行中仍可编辑。调用已在 `Qt.callLater` 内取值，一帧窗口内改值不影响本次调用——功能无误，但进行中可编辑会误导用户以为能改本次参数，且与“进行中整卡冻结”的布局表达不一致。
- **I18(b) Shift 加速**：ADR-452 给上 pane 拖动柄加了键盘等价（上下键按一行行高调高度），但无 Shift 加速；从默认 4 行调到上限 600px 需按几十次，拖动仍是唯一的连续快路，键盘用户没有快路。
- **UploadContentCard.maxContentLength 死属性**：卡片声明 `property int maxContentLength: 10000`，页面也传入，但卡片自身从不使用该属性（上限的截断 + 计数在 UploadContentArea，超限校验在 UploadSubmitHandler）。ADR-457 盘点时已确认，留待本轮清理。

## 改动清单

### I15b：25 个参数输入绑本卡标志禁用（P2）

`settings/CharStatsSyncSection.qml`：9 张有参数卡的 25 个输入各加 `enabled: !root.<本卡>Busy`，与本卡按钮同一标志；另各补 `objectName`（与 id 同名）供探针定位（ADR-457 对话框同款）：

| 卡 | 输入 | 标志 |
|---|---|---|
| 按日明细传输 | 天数 SpinBox ×1 | dailyDetailBusy |
| 按日明细删除 | 起止日期 TextField ×2 | dailyDetailDeleteBusy |
| 区间汇总 | 起止日期 TextField ×2 | dailyRangeSummaryBusy |
| 区间单字榜单 | 起止日期 ×2 + TopN / 最低次数 SpinBox ×2 | dailyRangeRankingBusy |
| 区间对比 | 基准 / 对比起止日期 ×4 + TopN / 最低次数 ×2 | dailyRangeComparisonBusy |
| 单字历史轨迹 | 单字 + 起止日期 TextField ×3 | dailyCharHistoryBusy |
| 学习分析报告 | TopN / 最低次数 SpinBox ×2 | reportBusy |
| 按日趋势 | 天数 SpinBox + 截止日期 TextField ×2 | dailyTrendBusy |
| 今日单字榜单 | TopN / 最低次数 SpinBox + 指定日期 TextField ×3 | dailyRankingBusy |

- 无参数的卡（快照 / 导入 / 恢复 / 按日明细恢复 / 账本 / 回执）无输入可绑；两处纯本地指纹开关与四个「取消」按钮同 ADR-452 一样不进守卫。
- 禁用只跟标志走，不另加状态；标志的置 / 清路径不动（调用返回即清，信号不清，ADR-452 同款）。

### I18(b)：拖动柄上下键 Shift ×5（P2）

`typing/TypingMainLayout.qml`：上下键处理里步长改为行高（为 0 时退 10px）×（Shift 按住 ? 5 : 1），钳制仍走 `setUpperPaneHeight`（下限 2 行、上限 600px）；无 Shift 时仍是一行一步，与 ADR-452 行为一致；`event.accepted = true` 不动，不冒泡到页面快捷键；拖动本体、焦点环、Tab 链均不动。

### maxContentLength 死属性清理

- `upload/UploadContentCard.qml`：删 `property int maxContentLength: 10000` 声明；头部注释改写权属——上限由 UploadContentArea（截断 + 计数）与 UploadSubmitHandler（超限校验）持有。
- `pages/UploadTextPage.qml`：不再向内容卡传入上限；页面仍持有属性，只传给内容显示区与提交校验（两处传入）。

## 决定

1. **I15b 按本卡标志禁用，不另加状态**：参数输入的禁用绑定与按钮共用同一标志；进行中可编辑是误导性可编辑，不是功能缺口，故只做禁用接线，不改调用取值时序（仍是 callLater 内取值）。
2. **I18(b) Shift 步长取 ×5，不取跳到极值**：×5 是常见键盘加速倍率（约 349px 一步，600px 上限内最多两步到顶）；跳到极值会丢掉中间高度的精确调节，且与“拖动是连续快路、键盘是步进快路”的分工不一致。
3. **死属性删声明、页面删传入，不留兼容**：属性自始未被卡片自身使用，无外部 QML 引用（全仓 grep 只有页面传入一处）；上限的两处真正持有方不动，校验与截断行为零变化。
4. **探针定位用 objectName（与 id 同名）**：25 个输入此前只有 id，场景无法按 objectName 定位；补 objectName 与按钮侧既有 objectName 惯例一致，不改 id。
5. **I15a 仍不做**：字符统计 I/O worker 化是后端改动（Adapter 方法全同步、信号调用内同步发出），不在第三遍交互范围内，继续留待后续轮次。

## 验证

- 目标测试：新增 `tests/test_qml_no_labels_pass3_leftovers.py` 5 则（25 输入逐个锁死 id → 同名 objectName → 本卡标志禁用绑定、输入只跟本卡标志、上下键 Shift ×5 两处 + 步长表达式 + 受理、内容卡无上限属性且只剩导入信号、页面只向内容显示区与提交校验传上限）全部通过；`tests/test_qml_no_labels_pass3_char_stats.py` 同步更新（enabled 绑定总数 37 → 62，逐卡计数改为按钮 + 输入）后 6 则全过；`tests/test_qml_upload_page.py` 与 `tests/test_qml_no_labels_pass1_inventory_upload_weakchars.py` 各一处承接点更新（内容卡断言改属性不存在、页面“三处传入”注释改“两处”）后全过。五文件合计 52 passed。
- 场景：新增组件场景 `component-char-stats-sync-inputs-busy` 15/15（置 dailyDetailBusy 时天数输入失能、他卡输入不受影响；置 dailyRangeRankingBusy 时榜单卡四输入失能；清标志后恢复可编辑；警告 0）；扩展 app 场景 `app-typing-resize-handle-keyboard`（15 步，原 11 步 + Shift 两步）：Down 200 → 269.78（一行），Shift+Down 200 → 548.91（恰好五行，行高 69.78），Shift+Up 回到 200.0，15/15（警告 6，均为既有 TypingPage 信号参数 deprecation 旧噪声，与本轮改动无关）。
- ruff：改动的 4 个 Python 测试文件 `ruff check` 与 `ruff format --check` 均通过（新文件 format 初版一处换行，已修）。
- 截图：`hidden_files/screenshots/adr458/` before/after 各 3 张（capture_adr458.py；before 用改前 HEAD 6621417 worktree 跑同一脚本）。目视复核通过：打字页 Shift+Down 改前上 pane 只加一行（200 → 269.78，分数行约 400），改后加五行（200 → 548.91，分数行约 695）；设置页进行中态改前天数 SpinBox 仍是黑色可编辑态，改后置灰失能（本主题失能态为浅灰字，转圈仍在行末）。改前截图脚本初版以 objectName 定位 SpinBox 失败（改前无该属性），已改以「最近天数」文本为锚，前后两版通用。
- 全量测试：6437 passed / 4 failed（421.62s；上轮 6433 passed / 3 failed）。`compare_full_run.py` 比对基线：新增失败节点 1 个——`test_spinbox_ranges_and_defaults`（Phase 8 旧测试的正则假定 `id: reportTopNSpinBox` 后紧跟 `from:`，本轮插入 objectName / enabled 两行致匹配失败；已放宽正则、范围与缺省值断言不变，针对性重跑 20 passed）。其余 3 个失败节点与上轮完全相同且全在 `fail_after.txt` 基线内（`test_real_client_boots_without_qml_errors`、`test_every_scenario_passes`、`test_scenarios_are_free_of_qml_noise`，均为既有 QML 警告），新增失败 0。
- 全量场景：43 个，失败 11 个，与 ADR-457 轮的 11 个同名（新增组件场景在套件内同样通过：`component-char-stats-sync-inputs-busy` 15/15；扩展后的 `app-typing-resize-handle-keyboard` 15/15，套件内同样通过）；其余 32 个通过。
- docs 校验：`verify-framework.sh` 通过（13 通过 / 14 警告 / 0 错误，警告为 skills 缺状态标记旧项，与往轮相同）。

## 已知局限与遗留

- I15a 字符统计同步调用仍是 GUI 线程同步 I/O，操作期间界面冻结与今天一致；worker 化是后端改动，留待后续轮次（与 ADR-451 I14a / ADR-452 遗留同款）。
- R4 第三遍审计 I1–I20 至此全部收口，且 ADR-452/453/455/456/457 的子遗留（I15b、I18(b) Shift 加速、内容卡死属性）已清零；新主线“布局自己会说话”在客户端的落地范围已覆盖开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页 + 载文中心。下一轮方向待用户定。
