# ADR-136: Phase 7-part2——增量导出写盘确认两段提交

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 6-part2（ADR-132）落增量快照时，水位推进与写盘的顺序是
“先标水位、后写盘”：服务层 `export_delta_snapshot()` 返回前即
`mark_synced()`，CLI 在标水位之后才写文件，Phase 7-part1 的
`CharStatsAdapter.exportSnapshot()` 同样先调服务导出、再写盘。
ADR-135 把这点如实记为已知取舍——增量导出先推进水位、后写盘，
若写盘失败（磁盘满、路径不可写），失败的那批增量不会再出现在
下次增量导出里，只能改用全量导出重发——并明确缓解方式（水位
回滚 / 导出后确认的两段提交）需单独立项。本轮就是该立项：三条
写盘路径（服务内存内调用除外，见下）全部改为“写盘成功后才推进
水位”，写盘失败时增量不丢。

## 决策

- 服务层新增两段提交 API（`CharStatsService`）：
  - `prepare_delta_snapshot()`：先 flush 再读脏行，产出 kind 为
    `delta` 的快照 dict，不推进水位；
  - `confirm_delta_export(payload)`：只接受准备产出的增量快照原样
    传入（kind 非 `delta`、条目缺合法 `ch`、有条目却缺
    `exported_at` 均 ValueError），按 payload 列出的字与
    `exported_at` 调仓库 `mark_synced()`，返回标同步字数；空增
    量确认是空操作。确认只标准备时列出的字：准备后新产生的脏
    行不在确认之列，下次增量仍会导出它们。
- `export_delta_snapshot(mark_synced=True)` 改为 prepare + confirm
  的组合，行为不变，但语义收窄并写进文档：`mark_synced=True`
  意味着调用方取到 dict 的那一刻起即视为已交付——只适用于
  dict 不再经磁盘写盘的内存内调用。凡是要写盘的调用方一律改
  走 prepare + confirm，不得用本方法先标水位、后写盘。
- CLI `scripts/char_stats_sync.py export --delta` 改为先写盘、写盘
  成功后才 `mark_synced()`：写盘失败（文件写 / stdout 打印抛
  OSError）返回码 2 并打印“水位未推进”，水位不动；`--no-mark-synced`
  仍只预览不推进。stdout 路径同样先打印、后标水位。
- QML 入口 `CharStatsAdapter.exportSnapshot(delta=True)` 改为
  prepare → 写盘 → confirm：写盘失败发 `charStatsSyncFailed`
  且水位不动（脏行仍在，随后成功导出仍含同一批增量）；确认
  在写盘成功后进行，写盘成功且确认成功才发
  `charStatsSyncExported`。全量导出路径不动，Bridge 与 QML
  区块零改动（信号与槽的契约不变）。

## 有意不做的事

- 不做恢复（整表替换）的界面入口：仍只走 CLI（ADR-135 的决定
  不变），本轮不碰恢复路径。
- 不给水位加跨进程版本号 / 逐行版本比对：prepare 与 confirm
  之间若有并发写盘（仅异步 flush 路径理论上可能），确认会标
  准备时列出的字；CLI 与 QML 入口均为同步单线程写盘路径，
  期间无交错写盘，见“已知取舍”。不为理论竞态引入版本号
  字段与快照格式升级（schema_version 仍为 1）。
- 不改合并语义与快照格式：kind、max 合并、幂等、导入行标脏
  再传播均与 Phase 6 一致；不做远端传输与求和式合并。

## 已知取舍

- 服务层本身不写盘，故无法仅凭 `export_delta_snapshot()` 的
  返回值判断磁盘是否落盘：内存内调用的“返回即交付”语义是
  诚实的约定，不是两段提交的漏洞——写盘类调用方必须用
  prepare + confirm，测试锁死两条路径（服务层两段提交测试与
  Adapter / CLI 写盘失败测试），防止后人把写盘路径改回旧顺序。
- 确认按字标水位，不校验各字在准备后是否又被改写：若准备与
  确认之间同一字又被新击键改写（同步写盘路径下不会发生），
  确认会把该字的新脏态一并清掉——与 ADR-132 既有的“读行与
  标水位之间新击键被一并标同步”同款残留，单进程离线导出场景
  下不构成实际风险；要根除需逐行版本，属后续立项，不在本轮。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase7_delta_export_confirm.py`：服务层
  prepare 不推进 / confirm 推进 / 确认只标准备字 / 非增量确认
  拒绝 / 空增量空操作 / 旧方法内存内语义保持；Adapter 写盘
  失败（不存在的目录）发 failed 且水位不动、随后成功导出仍
  含同一批增量、成功后水位推进；CLI 写盘失败返回码 2 且
  SQLite `is_dirty` 仍为 1、写盘成功后 `is_dirty` 清零、stdout
  路径打印后标水位；ADR-136 文件存在且含两段提交方法名。
- 既有同步测试组（phase7 QML 入口、delta、sync、safety、
  phase6 收口）与新测试共 87 测全过。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试与 Phase 7-part1 基线逐项比对（见提交信息），无新增失败。

## 后续

- Phase 7-part2 完成；Phase 7 后续候选仍为远端传输、求和式合并、
  更细粒度学习分析、AI Typing Coach（见 ARCHITECTURE.md 后续方向表）。
- 增量导出写盘失败的水位回滚问题自本轮起关闭：新写盘路径
  均已两段提交，不得再以“顺手”名义改回先标水位、后写盘。
