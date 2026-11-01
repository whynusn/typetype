# ADR-163: Phase 11-part2——按日明细设置页 QML 入口（导出 + 预览 + 确认后导入）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 11-part1（ADR-162）把按日明细落为领域 + Service + CLI，
设置页仍无入口：用户要搬运单字明细只能走 CLI daily-export /
daily-import。Phase 7-part1（ADR-135）与 Phase 9-part4（ADR-156）
已定型“先 CLI、后 QML”的节奏与信号隔离口径，本轮按同款
节奏把 part1 接到设置页，不新增任何统计口径与传输语义。

缺口实测：part1 的 Service 三路入口（export_daily_detail /
preview_daily_import / import_daily_detail）已有目标测试覆盖，
但 Adapter / Bridge / CharStatsSyncSection 三层均无按日明细
入口；QML 侧若直接复用快照导入卡，会把“max 合并、幂等”
的快照语义与“加法合并、仅回执防重”的明细语义混为一谈。

## 决策

- Adapter 新增三路方法与五路信号：
  exportDailyDetail（区间与 buildDailyTrend 同款：今天起往前
  days 天，1–365 校验，文件内容即完整载体 dict，与 CLI
  daily-export --out 逐项一致）发 charStatsDailyDetailExported /
  ExportFailed；previewDailyDetailImport 发
  charStatsDailyDetailImportPreviewed；importDailyDetail 发
  charStatsDailyDetailImported；预览与导入失败共用
  charStatsDailyDetailFailed（与恢复入口同款：两步属同一
  确认流程）。导出失败走专用信号，不清空导入预览状态；
  三路方法无服务、参数非法、读 / 写文件失败、载体非法时
  均发失败信号、不抛异常（QML 路径无 try 接应）。
- Bridge 转发五路信号并提供对话框槽与直写路径槽：
  exportCharStatsDailyDetail（保存对话框，缺省
  char-stats-daily-detail.json）/ exportCharStatsDailyDetailTo、
  previewCharStatsDailyDetailImport（打开对话框，选中后走
  预览）/ previewCharStatsDailyDetailImportFrom、
  importCharStatsDailyDetailImportFrom（只由 QML 确认对话框
  在用户确认后调用；直接调本槽而不先预览的调用方须自担
  加法不可撤销的风险）。
- 设置页同一区块内新增“按日明细传输”卡片（天数 SpinBox
  1–365、缺省 30，导出按钮与预览按钮，独立状态行）与确认
  对话框：预览成功且 already_imported 为假时弹对话框，展示
  imported / new / changed 与前 20 行 changed_rows；已导入过
  的文件预览时只改状态行、不弹对话框（真实导入将是
  no-op）。SettingsPage 与 qmldir 零改动（沿用 Phase 8-part2
  在同一区块内加卡片的做法）。
- 确认对话框必须明示两点，且不设备份：加法合并无法撤销，
  导错文件无法靠“再导一次”撤销；不写恢复前备份——备份的
  日明细同样只能加法导入，起不到回滚作用，设了反而误导
  （与 ADR-162“CLI daily-import 不设 --backup-to”同款理由）。
  导入前核对的唯一安全网就是预览报告本身。
- 纯领域 / Service / CLI 一行未动；快照 / 增量 / 恢复 /
  水位一律不动；多设备水位同步仍属后续候选（回执只防同一
  文件重复导入，不防区间重叠的不同文件，见 ADR-162）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase11_daily_detail_qml.py`
  （Adapter 导出往返与窗口、空区间空载体、无服务与非法天数
  发失败、预览不写盘、导入加法合并与重复导入 no-op、非法
  文件零写盘；Bridge / Adapter / QML 静态契约：信号、槽、
  接线、卡片按钮与确认对话框、信号处理函数的名字与调用
  关系；ADR 立项）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff，
  权威校验以项目 .venv 为准，见 ADR-162）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 goal 隐藏 venv 的 qtlibs 以补 libEGL）
  与基线逐项比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做多设备水位同步：回执只防“同一文件重复导入”，不防
  “同一设备两次导出区间重叠的不同文件”（指纹不同，是不同
  传输）——调用方导出时应选不重叠的区间。
- 不做加法导入的回滚与备份：见上，备份起不到回滚作用。
- 不改日行字段或榜单口径；载体校验、指纹、加法合并、预览
  与 CLI 四路仍以 part1 测试为一致性回归锁。
- 不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 11-part2 完成；设置页按日明细入口至此完整（导出 /
  预览 / 确认后导入），与快照同步入口并列。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把回执说成
  水位同步。
