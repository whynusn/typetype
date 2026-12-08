# ADR-180: Phase 19-part1——CLI 按日审计视图补齐

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

按日链路在设置页侧已闭环（ADR-153–179）：趋势、榜单、
账本、回执的查看与导出在 QML / Adapter / Bridge / Service /
Repo 五层齐全，Phase 18 更以总收口门禁串起了整条链路。
但 CLI 侧留了一个不对称缺口：`scripts/char_stats_sync.py`
只有 `daily-export-ledger`（账本列表，stdout），没有
`daily-import-receipts`（回执列表），且账本命令没有 `--out`
写盘——离线审计、脚本比对、故障排查时只能走设置页，
与 daily / daily-ranking / daily-export 等命令“--out 缺省
stdout”的 CLI 惯例也不一致。本轮只补这一处 CLI 对称性，
不新增任何统计口径、载体格式、导入判定与界面组件。

## 决策

- 新增 `daily-import-receipts` 子命令（`--db` / `--out`）：
  只读，`init_db` 仅补建表；stdout 打印
  `{"entries": [...]}`，每行 `fingerprint` / `imported_at` /
  `row_count`，指纹为完整指纹（QML 回执卡缺省只展示前
  12 位，CLI 不截断）；空回执表打印空列表，不读成错误。
- 给既有 `daily-export-ledger` 加 `--out`：stdout 载荷不变
  （仍为 `{"entries": [...]}`，向后兼容 Phase 12 的旧调用
  形态——`Namespace` 无 `out` 属性时仍可调用）；`--out`
  写盘时载荷与 stdout 相同、格式与 daily 等命令同款
  `indent=2` + 末尾换行；写盘失败返回码 2 且不改库。
- 两路命令共用 `_emit_audit_payload` 一个输出口：stdout
  紧凑 JSON、写盘缩进 JSON，写盘失败只向 stderr 报错、
  不向 stdout 打印载荷，避免脚本误把错误输出当审计数据。
- 口径说明：CLI 写盘文件与 stdout 载荷相同；与 QML 导出
  文件的 entries 部分同口径（同一行字段、同一完整指纹），
  但 QML 文件外层另含 `ledger_supported` /
  `receipt_supported` 标记，CLI 文件不附带——不得把两者
  说成逐字节相同文件。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo：回执与账本
  的查看口径、信号、对话框一律不动。
- 不改载体格式、指纹算法、加法合并语义、账本与回执的
  记账时机；不做回执删除 / 编辑，不做导入侧区间重叠检测。
- 不做多设备水位同步：回执仍是导入方本地事实记录，
  不是设备维度水位（ADR-179 的边界至今有效）；设备维度的
  增量口径仍属下一阶段立项时先定的事项，本轮不定。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不碰 main 分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase19_part1_daily_audit_cli.py`
  （空回执诚实空列表、真实导入后回执恰 1 行且指纹与导入
  报告一致且为 64 位、重复导入 no-op 后回执仍恰 1 行、
  回执 --out 缩进写盘且 stdout 为空、回执写盘失败返回码 2
  且库不变、账本 --out 载荷与 stdout 相同且写盘失败返回码 2、
  无 out 属性旧 Namespace 仍可调用、两命令解析接线）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对：2373 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，新增失败为 0；29 项全部是基线已有项，
  基线另有 5 项现已通过（ui_probe 隔离 / 冒烟 / 场景自检类，
  与 ADR-178、ADR-179 的收口比对一致）。

## 后续

- CLI 按日审计视图至此与设置页侧对称：账本与回执均可
  在 CLI 查看与写盘，离线审计不再依赖设置页。
- Phase 19 后续部分（若立项）仍先定设备维度增量口径，
  再谈多设备水位同步；官方（52dazi）格式迁移仍被用户
  决策阻塞。
