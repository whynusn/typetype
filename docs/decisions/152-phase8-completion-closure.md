# ADR-152: Phase 8 完成宣告——字符统计学习分析报告收口（Phase 8-part5）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 8 自 part1（ADR-139）起，把字符统计从“只进不出的明细”
做成一份纯本地、只读、可存档的学习报告：part1 落领域聚合 +
Service + CLI，part2 接到设置页（只展示、不写盘），part3 补
参数面板，part4 补设置页导出（系统保存对话框）。part4 之后，
设置页报告链路已完整：查看（按面板参数生成）→ 展示（总量 +
三榜 + 分桶 + 状态行）→ 导出（按同一参数写 JSON），CLI 仍保留
为程序化与运维路径。本轮不再抽取新子系统：实地审计 Phase 8
的既定范围是否全部落地，把收口不变量固化为自动化门禁，并
宣告 Phase 8 完成；未完成或有意不做的项如实列在“不做 / 后续”
中，不以宣告掩盖。

编号说明：Phase 8 的 ADR 不是连续的——139（part1）、140（part2）
之后，141–149 是同一天并行落地的 fork 重实现 ADR（事件日志上限、
分片源历史恢复、峰值守卫、单调时钟、和弦模式、布局与快照、
错一罚五、自定义成绩文本、字提示方案导入），part3 / part4 随后
编号为 150 / 151，本收口为 152。收口断言的是 Phase 8 四轮各自
的 ADR 存在，而非编号连续。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part4 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---|
| part1 | 纯领域 `char_stats_report.build_char_stats_report(stats, top_n=10, min_count=5)`：全库 totals + 错误率 / 平均耗时 / 练习次数三榜 + 错误率四档分桶；榜单与分桶只统计 `char_count >= min_count`（缺省 5）的达标字，并列按码点断平，报告无时间戳；`CharStatsService.build_report()` 先 flush 再读库全集，报告本身不写库；CLI 新增 `report` 子命令（`--db / --out / --top-n / --min-count`，参数非法或写失败返回码 2 且不写盘、不改库） | 139 |
| part2 | `CharStatsAdapter.buildReport(top_n, min_count)` 与 loaded / failed 两路信号（无服务或参数非法发 failed、不抛异常）；Bridge 转发信号并提供三重载槽；`settings/CharStatsSyncSection.qml` 同一区块内新增报告卡（查看按钮，缺省参数）与卡外展示区（总量行 + 三榜 + 分桶 + 状态行，`reportLoaded` 为假时隐藏）；报告只读，生成不写盘、不改库、不推进快照水位 | 140 |
| part3 | 同一报告卡内参数行：榜单字数 `reportTopNSpinBox`（1–50，缺省 10）与最低次数 `reportMinCountSpinBox`（1–100，缺省 5），按钮按面板参数调 part2 已有的双参槽；空榜文案跟随本次 min_count（`reportMinCountShown`），不再硬编码 5 次；后端一行未动 | 150 |
| part4 | `CharStatsAdapter.exportReport(path, top_n, min_count)` 与 exported / exportFailed 两路信号（导出失败不用 reportFailed，以免清空已展示报告）；Bridge 转发信号并提供系统保存对话框槽（AcceptSave / 缺省后缀 json / 缺省文件名 `char-stats-report.json`，用户取消不调用 Adapter）与直写路径槽；同一报告卡内新增导出按钮（按面板参数导出，成功与失败只改状态行、不碰展示区）；导出不改库、不推进快照水位，写盘格式与 CLI 一致（indent=2 JSON + 末尾换行） | 151 |

### 2. 链路闭环的另一端：经 Adapter 的查看 → 导出往返

收口门禁 `tests/test_phase8_closure.py` 用真实 SQLite 库、经
CharStatsAdapter 信号跑通整条界面链路，而非只断言文件存在：
查看结果与同参数 `build_report()` 一致、重复生成结果一致且库
未改动；导出文件与同参数 `build_report()` 一致（indent=2 +
末尾换行）、totals 不受 min_count 影响、min_count 高于全库时
榜单与分桶全空而 totals 仍是全库；导出失败发专用 exportFailed、
不发 reportFailed、已展示报告不被清。

### 3. 链路文件与格式不变量

- 领域：`src/backend/domain/services/char_stats_report.py`
  （`build_char_stats_report`，无 Qt、无 IO、不改输入行）。
- 服务：`CharStatsService.build_report(top_n, min_count)`；CLI
  `scripts/char_stats_sync.py` 的 `report` 子命令齐全。
- Adapter：`buildReport` / `exportReport` 两个入口齐全，四路信号
  （loaded / failed / exported / exportFailed）齐全，无服务时均
  发失败信号、不抛异常。
- Bridge：四路信号转发齐全，槽齐全（`buildCharStatsReport`
  三重载、`exportCharStatsReport` 对话框槽、
  `exportCharStatsReportTo` 直写槽）。
- QML：`src/qml/settings/CharStatsSyncSection.qml` 同一报告卡内
  参数行 + 查看按钮 + 导出按钮，卡外展示区，四路信号处理器
  齐全；导出失败处理器只改状态行、不碰 `reportLoaded`（生成
  失败处理器才是唯一清展示区的那一个）。
- 格式：报告无时间戳、同一输入同一输出；条目复用
  `CharStat.to_dict()`；错误率与平均耗时保留 1 位小数；导出
  文件为 indent=2 JSON + 末尾换行，与 CLI `--out` 一致。

## 决策

- 宣告 Phase 8 完成：范围 = 字符统计本地学习分析报告的完整
  链路（领域聚合 + Service + CLI + 设置页查看 / 参数 / 导出）。
  后续字符统计工作按新需求立项，不再挂 Phase 8 名下。
- 新增收口门禁 `tests/test_phase8_closure.py`（8 测）：Phase 8
  四轮 ADR 存在且收口 ADR 存在、经 Adapter 的查看 → 导出往返
  与只读性、重复生成一致性、min_count 口径、导出失败隔离、
  领域 / 服务 / CLI / Adapter / Bridge / QML 的界面表面齐全、
  导出失败处理器不碰 `reportLoaded`。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `test_phase8_closure.py` 9 测 + 报告相关组
  （part1 / part2 / part3 / part4 既有测试）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做按日 / 按会话趋势：库行只有累计值与 last_seen，没有按日
  明细；趋势需要先立项“会话 / 日粒度记录”子系统，不得用累计
  值反推趋势（见 ADR-139 排除决定）。
- 不做远端传输与求和式合并：仍未立项（见 ADR-138）。
- 不做报告 JSON 的导入：报告不是快照格式、不可导入，导入仍
  走快照导入卡（见 ADR-151 排除决定）。
- 不做导出后自动打开文件或自动导入。
- 不改 Phase 6/7/8 的纯领域、服务、仓库协议与 CLI 一行；不改
  SettingsPage 与 qmldir；不碰 fork 试算分支与 main 分支；
  不动三仓中的另外两仓（open-typing-texts / ott-source-hub）。

## 后续

- Phase 8-part5 完成；下一轮按新需求立项（按日趋势需先有日粒度
  记录子系统、远端传输与求和式合并仍未立项，均为候选）。
- 报告口径变更时，CLI、Adapter 查看与导出三路必须同参数同输出，
  本收口门禁的往返测试即为该一致性的回归锁。
