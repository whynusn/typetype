# ADR-139: Phase 8-part1——字符统计本地学习分析报告

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 6/7 已把字符统计做成可搬运的离线资产：导出 / 导入合并 /
增量两段提交 / 恢复（ADR-131–138），薄弱字练习已能按错误率出
材料（ADR-120–129）。但库本身仍是“只进不出”的明细：用户想
回答“我总体练了多少、错了多少、哪几个字最弱、最慢、练得最多”
时，只能翻明细或看薄弱字单榜。ARCHITECTURE.md“后续方向”把
“更细粒度学习分析”列为低优先级候选——本轮把它落为第一项：
一份纯本地、只读、可存档的学习报告，不引入任何新数据源。

## 决策

- 新增纯核心 `src/backend/domain/services/char_stats_report.py`：
  `build_char_stats_report(stats, top_n=10, min_count=5)`，无 Qt、
  无 IO、不改任何输入行。报告结构见模块 docstring：totals（全库
  口径）+ 三榜（错误率 / 平均耗时 / 练习次数）+ 错误率四档分桶。
- `CharStatsService.build_report(top_n, min_count)`：先 flush 再读
  仓库全集（与 `export_snapshot()` 同款理由——`get_all()` 只含本
  会话缓存，会漏掉库里从未 warm 的字），报告本身不写库。
- CLI 新增 `report` 子命令（`scripts/char_stats_sync.py`）：
  `--db / --out / --top-n / --min-count`；只读生成报告 JSON，
  参数非法或输出写失败返回码 2 且不写盘、不改库。
- 防噪声约定（本轮的核心取舍）：
  - 榜单与分桶只统计达标字：`char_count >= min_count`（缺省 5）。
    1 次样本的 100% 错误率、0 次字不进榜、不进桶；totals 不受
    `min_count` 影响，始终反映全库。
  - 并列按码点升序断平（错误率并列再按次数降序、再按字升序；
    平均耗时同款；次数并列按字升序），排序键全部可复现。
  - 报告不带生成时间戳：同一输入同一输出，便于存档比对；
    需要时间时由调用方在文件名 / 外层记录，不进报告口径。
  - 条目复用 `CharStat.to_dict()`，不另造字段口径；错误率与
    平均耗时均保留 1 位小数，与既有序列化一致。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase8_char_stats_report.py`（纯函数
  合计 / 榜单 / 分桶 / 空库 / 参数校验、Service 仓库全集读取、
  CLI stdout 与 --out、CLI 非法参数返回码 2 且不写盘、ADR-139 存在）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）：1988 passed / 26 failed / 4 skipped /
  3 errors；总数较 Phase 7-part4 基线（1975 passed / 28 failed /
  4 skipped / 6 errors）+13 通过，恰为本轮新增 8 测与 5 个既有
  ui_probe 基线节点本轮转过之和；失败集（29 节点，含 1 个由
  ERROR 转 FAILED 的同名基线节点）是基线 34 节点的子集，新增
  失败为 0。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做 QML 入口：设置页 / 个人页的报告展示属 Phase 8-part2 候选，
  本轮只落地领域 + Service + CLI 程序化路径，不宣称“界面已上线”。
- 不改快照合并语义：报告只读聚合，max 合并、幂等、增量水位
  全部沿用 Phase 6/7 既有行为；求和式合并仍未立项（ADR-138）。
- 不做远端传输与快照签名：与 ADR-138 的排除决定一致，报告是
  本地文件的派生视图，不当成不可信输入做验签。
- 不做按日 / 按会话趋势：库行只有累计值与 last_seen，没有按日
  明细；趋势需要先立项“会话 / 日粒度记录”子系统，不得用累计
  值反推趋势。
- 不动三仓中的另外两仓（open-typing-texts / ott-source-hub）与
  main 分支；本轮只改 typetype 的 dev/overhaul，提交只留本地。
- 不合并 fork 试探分支：`dev/fork-cherry-pick-eval` 的合并仍待用户
  确认，本轮不碰它。

## 后续

- Phase 8-part1 完成；候选 part2：报告 QML 入口（设置页 / 个人页
  展示）、按日趋势（需先有日粒度记录）、远端传输与求和式合并
  （仍未立项，需单独决策）。
