# ADR-165: Phase 12-part1——按日明细导出区间账本（本机守卫，非水位同步）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 11（ADR-162 / ADR-163 / ADR-164）把按日明细做成了可离线
搬运的载体，但如实留下了一个缺口：导入回执只防“同一文件重复
导入”，不防“同一设备两次导出区间重叠的不同文件”——后者指纹
不同，导入侧会 double-count；ADR-164 的原话是“调用方导出时
应选不重叠的区间”。本轮把这句“应”变成机器可执行的守卫：
导出方本地记一本账，下次导出先查账，重叠默认拒绝。

## 决策

- 新增纯领域模块
  `src/backend/domain/services/char_daily_export_ledger.py`：
  账本行 `DailyExportLedgerEntry`（指纹 / 声明区间 / 行数 /
  导出时间）+ 闭区间重叠判定 `ranges_overlap` 与
  `find_overlapping_ranges`（相邻不重叠，非法日期 ValueError）。
- 仓库新增 `daily_export_ledger` 表（主键 = 传输指纹）与
  `list_daily_export_ledger()` / `record_daily_export()`：
  同一指纹只保留首次记录（INSERT OR IGNORE），重导出不新增行。
- Service 新增 `list_daily_export_ledger()` 与
  `export_daily_detail_guarded(start, end, allow_overlap=False)`：
  先 flush 再读日表（与既有导出同款理由），再查账本——重叠且
  未放行时返回 `exported=False、payload=None`，不写账本；
  放行或无重叠时产出载体并记账；空导出恒放行且不记账；
  日仓缺失或仓库无账本能力时退化为只读导出
  （`ledger_supported=False、recorded=False`，与回执
  `receipt_guarded` 退化同款语义）。
- CLI：`daily-export --guarded [--allow-overlap]` 与新子命令
  `daily-export-ledger`（只读打印账本）。守卫拒绝时返回码 2
  且不写输出文件；写盘成功后才记账，写盘失败不记账
  （ADR-136 两段提交同款理由）；`--allow-overlap` 显式放行。
- 既有只读导出 `export_daily_detail()` 与不带 `--guarded` 的
  CLI 导出一行不改：守卫是新增的可选路径，不是默认行为变更，
  Phase 11 收口门禁的“导出只读”不变量继续成立。

## 记账规则（本轮锁死，调用方不得另行解释）

- 只记非空导出：空载体不含任何传输，记下它只会挡住日后
  该区间真正有数据时的导出，故空导出永不记账。
- 同一指纹只保留首次记录：同一批数据换声明区间重导出
  （指纹与区间无关，见 ADR-162）是同一份传输，不新增行。
- 账本只存于导出方本地库，不随载体传输：导入方无法据此
  判断“这批数据是否已被别人导过”。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做多设备水位同步：本账本不是水位——它没有设备维度、
  不跨库传播、不参与导入侧判定；ADR-131 的原话至今有效，
  不得把账本说成水位同步。真正的设备维度增量口径仍属后续立项。
- 不做导入侧区间重叠检测：导入方只认回执与整包校验；重叠
  的不同文件导进来仍会加法合并——守卫的责任在导出侧，导入侧
  不替导出方背“区间选错了”的锅。
- 不做 QML / Adapter / Bridge 入口：本轮是后端 + CLI 的 part1，
  与 Phase 6-part1 / Phase 11-part1 同款分工；设置页入口属
  part2 候选，本轮不碰 QML、不改 SettingsPage 与 qmldir。
- 不改载体格式、指纹算法、加法合并语义与回执表；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase12_daily_export_ledger.py` 全过：
  纯重叠判定（相交 / 包含 / 相邻不重叠 / 非法拒绝）、账本持久化
  （记账、重开库仍在、同一指纹只留首次）、Service 守卫（首导
  记账、重叠拒绝且不记账、放行成功且不重复记账、不相交新增行、
  空导出不记账、只读导出不记账、无账本仓库退化）、CLI 守卫
  （重叠拒绝返回码 2 且不写输出文件、写盘失败不记账、
  daily-export-ledger 只读打印）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试与 `fail_after.txt` 基线按测试 ID 逐项比对，新增失败为 0
  （见提交信息）。提交只留本地，未 push，main 未动。

## 后续

- Phase 12-part2 候选：守卫导出的设置页入口（Adapter 守卫方法
  与信号 + Bridge 槽 + 传输卡片重叠提示），复用本轮 Service 方法，
  不另起口径。
- 多设备水位同步仍属后续立项；若立项，须先定设备维度的增量
  口径，不得把本账本说成水位同步。
