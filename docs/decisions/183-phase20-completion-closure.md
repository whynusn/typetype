# ADR-183: Phase 20-part2——Phase 20 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 20 只有 part1（ADR-182）：CLI 侧补齐破坏性命令的
导入前备份——restore / daily-import 加 --backup-to，新增
daily-restore 与仓库 replace_daily_range。本轮不新增任何
统计口径、载体格式、合并语义与界面组件：实地审计 part1
既定范围全部落地，把收口不变量固化为自动化门禁并宣告
Phase 20 完成。编号说明：Phase 20 的 ADR 是连续的——182
（part1），本收口为 183。

## 决策

- 宣告 Phase 20 完成：CLI 破坏性命令至此均有导入前备份，
  daily-import 的事后恢复路径由 daily-restore 闭环，设置页
  侧导入 / 恢复卡片的备份入口仍属后续候选，不在本轮立项。
- 收口门禁 `tests/test_phase20_closure.py` 固化以下不变量，
  均经 CLI 在真实 SQLite 库上跑通，而非只断言文件存在：
  源库按日导出 → 目标库带 --backup-to 导入（区间合并、
  区间外不动、备份只含导入区间、备份格式 indent=2 + 末尾
  换行）→ 备份恢复区间（日行回到导入前、区间外不动、
  回执与账本不动）→ 重导同一文件仍被回执挡为
  already_imported（applied_rows 为 0、区间保持恢复后值）；
  全量快照 restore 带 --backup-to（备份为全量快照、格式
  indent=2 + 末尾换行）→ 备份本身可再作 restore 输入、
  写回全新库即还原备份前状态；失败隔离（restore 备份写
  失败返回码 2 且库不变、daily-import 备份写失败返回码 2
  且库与回执不变、干跑与备份冲突返回码 2 且不写备份、
  非法恢复载体返回码 2 且零写盘、旧无 backup_to 属性的
  restore Namespace 仍可调用）；解析接线（restore /
  daily-import 的 --backup-to、daily-restore 的 --file /
  --db）与脚本静态契约（脚本不 import Qt、不启动 UI、
  不联网）。
- 恢复的边界必须说准：恢复只改日行本身，回执表与账本表
  一律不动，累计快照表与同步水位一律不动。恢复不是撤销导入——恢复是“把区间日行写回导入前的值”，不是删除
  “曾经导入过”的事实，不得把两者说成一回事。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo：本轮生产代码
  零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改载体格式、指纹算法、加法合并语义、账本与回执的
  记账时机；不做回执删除 / 编辑，不做导入侧区间重叠检测。
- 不给 daily-restore 再加 --backup-to：恢复本身就是撤销
  路径，调用方如需恢复前留档可用 daily-export 先导出。
- 不做多设备水位同步：回执仍是导入方本地事实记录，
  不是设备维度水位（ADR-179 的边界至今有效）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不碰 main 分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase20_closure.py` 7 项
  （ADR 齐全与边界、按日导出导入备份恢复重导闭环、全量
  快照备份可再恢复闭环、失败隔离、解析接线与脚本静态
  契约）+ 既有 Phase 20-part1 组与 Phase 19 / Phase 18
  收口组全过（四组共 40 项），证明收口未破坏 CLI 备份恢复
  入口与按日链路。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2402 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，按节点比对新增失败为 0；29 项全部是
  基线已有节点，基线另有 5 项现已通过（ui_probe 隔离 / 冒烟 /
  场景自检类，与 ADR-178–182 的收口比对一致）；唯一类别
  变化的节点是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
  问题，与本轮零生产代码改动无关。

## 后续

- Phase 20 完成；CLI 导入 / 恢复前备份与按日区间恢复至此
  全部收口。
- 按日链路（设置页 + CLI）至此全部收口；下一阶段候选仍是
  多设备水位同步（须先定设备维度增量口径）与 52dazi 官方
  格式迁移（仍被用户决策阻塞），均不在本轮立项。
