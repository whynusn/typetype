# ADR-190: Phase 24-part1——按日明细区间删除（Service + CLI）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 23 收口后，按日链路出现一个不对称：导入侧有了“区间重叠
预警”（ADR-188：预览明示、用户确认），但预警之后没有对应的
本地纠错手段。用户一旦确认导入了重叠文件（或事后发现某几天
的日行是错的），唯一的区间级补救是 daily-restore——它要求先有
一份载体文件：要清空一个区间，得先凭空拼一份该区间的空载体，
再走恢复流程；“删除几天日行”这个意图本身在产品里没有一等
入口。本轮把它补成一等能力，仍沿用 Phase 20/21 的分工：part1
先落 Service + CLI，设置页 QML 入口属 part2 候选。

## 决策

- Service 新增两方法（`char_stats_service.py`，紧随
  `restore_daily_detail` 之后，与恢复同款语义家族）：
  - `preview_daily_delete(start_day, end_day)`：干跑，只算区间内
    本机现有行数与有记录的天（`existing_rows` /
    `days_with_rows`），不 flush、不写库、不动回执与账本；区间先
    经 `check_day_range` 校验，非法即 ValueError；日仓缺失时
    `daily_repository` 为 False、计数为 0。
  - `delete_daily_detail_range(start_day, end_day)`：先校验区间、
    再确认日仓与 `replace_daily_range` 能力（缺失即 ValueError、
    零写盘），然后 flush、经仓库 `replace_daily_range([],
    start, end)` 在同一事务内删区间旧行——复用 Phase 20 的原子
    替换底座，不新增删除 SQL。返回 `deleted` 为 flush 后区间内
    实际删掉的行数。
- CLI 新增 `daily-delete --start DAY --end DAY [--db PATH]
  [--dry-run] [--backup-to FILE]`（`scripts/char_stats_sync.py`）：
  区间校验在开库之前，非法返回码 2 且不开库（新库文件都不建）；
  `--dry-run` 只打印预览 JSON，不删库；真实删除前 `--backup-to`
  先把区间当前日行写为按日明细载体（indent=2 + 末尾换行，空区
  间亦写空载体），备份写失败返回码 2 且不删库；`--dry-run` 与
  `--backup-to` 不能同用（与 daily-import 同款冲突语义）。
  备份文件本身就是 daily-restore 的合法输入：删除可逆，删错后
  用 daily-restore 把备份写回该区间即可还原。
- 语义边界（与恢复同款，测试逐项锁定）：
  - 删除只改日行本身：回执表与账本表一律不动。删除不是撤销
    导入——删后重导同一文件仍被回执挡为 already_imported。
  - 删除不改累计历史：累计快照表与同步水位一律不动，累计
    报告口径不变；日行删除只影响按日趋势 / 榜单 / 按日明细。
  - 预览与删除报告的行数口径有且仅有一处差额来源：预览不
    flush（会话内未落库的当日行不在计数内），删除先 flush，
    故删除报告才是权威值。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做设置页 QML 入口：Adapter / Bridge / QML 一行未动，入口属
  part2 候选；本轮的 Service 方法即为 part2 预留的后端。
- 不改合并语义、指纹算法、载体格式：删除不碰指纹与加法合并，
  不改 daily-detail 载体校验。
- 不做多设备水位同步：删除是纯本机区间操作，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase24_part1_daily_delete.py`
  16 项（Service 预览 3 项、Service 删除 5 项、CLI 6 项、解析
  接线与静态契约 2 项）。
- 相关既有组（Phase 11/12/16/17/18/19/20/21/22/23、跨仓 schema、
  SDK hub 客户端）与新组合计 252 项全过；ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2479 通过 / 26 失败 / 3 错误（较 Phase 23 收口恰好 +16，
  等于本轮新增的 16 项测试）；失败与错误节点 29 项全部是基线
  已有节点，新增失败为 0，基线另有 5 项现已通过（ui_probe 隔离
  / 冒烟 / 场景自检类，与 ADR-185–189 的收口比对一致）。

## 后续

- Phase 24-part1 完成；“预警后纠错”至此有了后端 + CLI 的完整
  闭环：预览 →（可选备份）→ 删除 →（删错时备份经 daily-restore
  写回）。下一轮候选是 Phase 24-part2 设置页 QML 入口（把本轮
  Service 方法接到传输卡后的删除卡片与确认对话框），或收口门禁。
