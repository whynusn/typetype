# ADR-181: Phase 19-part2——Phase 19 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 19 只有 part1（ADR-180）：CLI 侧补齐按日审计视图——
新增 `daily-import-receipts` 子命令（`--db` / `--out`，只读，
空回执诚实空列表，行含完整指纹），既有
`daily-export-ledger` 加 `--out`，两路共用
`_emit_audit_payload`（stdout 紧凑 JSON、写盘 indent=2 +
末尾换行，写盘失败返回码 2 且不改库，旧无 `out` 属性
Namespace 仍可调用）。本轮不新增任何统计口径、载体格式、
导入判定与界面组件：实地审计 part1 既定范围全部落地，
把收口不变量固化为自动化门禁并宣告 Phase 19 完成。
编号说明：Phase 19 的 ADR 是连续的——180（part1），
本收口为 181。

## 决策

- 宣告 Phase 19 完成：CLI 按日审计视图至此与设置页侧对称
  （账本与回执均可在 CLI 查看与写盘，离线审计不再依赖
  设置页；设置页侧链路本身已由 ADR-179 总收口）。
- 收口门禁 `tests/test_phase19_closure.py` 固化以下不变量，
  均经 CLI 在真实 SQLite 库上跑通，而非只断言文件存在：
  源库播种 → CLI 守卫导出 → 账本查看 → 跨库导入 → 回执
  查看 → 两路 `--out` 写盘 → 重复读取与重复导入后状态
  不变的完整闭环（同一 64 位指纹贯穿守卫导出账本行、
  导入报告与回执行三方，账本恰 1 行、区间为当日、
  行数 1，回执恰 1 行、行数 1）；CLI 条目与 Service 条目
  逐项一致，CLI 载荷只有 `entries` 一个外层键（QML /
  Service 载荷外层另含 `ledger_supported` /
  `receipt_supported` 标记，CLI 不附带——不得把两者说成
  逐字节相同文件）；两路 `--out` 写盘载荷与 stdout 载荷
  相同、格式为 indent=2 + 末尾换行、写盘时 stdout 为空；
  空库两路均为诚实空列表（stdout 与写盘同款）；两路写盘
  失败均返回码 2、stdout 为空、库状态不变；账本旧无
  `out` 属性 Namespace 仍可调用；两路解析接线与脚本静态
  契约齐全（`_emit_audit_payload` 由两路共用、脚本不 import
  Qt、不启动 UI、不联网）。
- 只读边界不变：两路审计命令本身不写库、不记账、
  不改日行（`init_db` 仅补建表）；查看与写盘均不推进
  任何水位；导出文件本身不是新的回执，不参与导入判定
  与重复导入 no-op；回执仍是导入方本地记录，不是多设备
  水位同步，没有设备维度、不跨库传播；ADR-131 的原话至今
  有效，不得把回执说成水位同步。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo：回执与账本
  的查看口径、信号、对话框一律不动；本轮生产代码零改动，
  只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改载体格式、指纹算法、加法合并语义、账本与回执的
  记账时机；不做回执删除 / 编辑，不做导入侧区间重叠检测。
- 不做多设备水位同步：回执仍是导入方本地事实记录，
  不是设备维度水位（ADR-179 的边界至今有效）；设备维度的
  增量口径仍属下一阶段立项时先定的事项，本轮不定。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不碰 main 分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase19_closure.py`
  （ADR 齐全与边界、CLI 全闭环、CLI 与 Service 同口径、
  两路写盘与失败隔离、空库诚实视图、旧调用形态与解析
  接线、脚本静态契约）+ 既有 Phase 19-part1 组与 Phase 18
  收口组全过，证明收口未破坏 CLI 审计入口与按日链路总收口。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2381 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，按节点比对新增失败为 0；29 项全部是
  基线已有节点，基线另有 5 项现已通过（ui_probe 隔离 / 冒烟 /
  场景自检类，与 ADR-178、ADR-179、ADR-180 的收口比对一致）；
  唯一类别变化的节点是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
  问题，与本轮零生产代码改动无关。

## 后续

- Phase 19 完成；CLI 按日审计视图至此与设置页侧对称，
  账本与回执均可离线查看与写盘。
- 按日链路（设置页 + CLI）至此全部收口；下一阶段候选仍是
  多设备水位同步（须先定设备维度增量口径）与 52dazi 官方
  格式迁移（仍被用户决策阻塞），均不在本轮立项。
