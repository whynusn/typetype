# ADR-188: Phase 23-part1——按日明细导入区间重叠预警（回执记区间 + 预览非阻塞提示）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 22 已收口（ADR-187）。实地核对 git log 后，下一阶段候选
（多设备水位同步、52dazi 官方格式）均仍被决策阻塞：前者须先定
设备维度增量口径，后者仍待用户决策（见 ADR-185“不做的事”），本
轮均不擅自立项。转而收窄 ADR-162 如实写明、至今未动的另一边界：
回执只防“同一文件重复导入”，不防“同一设备两次导出区间重叠的
不同文件”——后者指纹不同，照常加法合并、悄悄 double-count，而
导入预览除 changed_rows 外没有任何“这些天此前已导入过”的信号。
回执表当时只存 fingerprint / imported_at / row_count，连“此前导
过哪些天”都无从算起，预警无从谈起。

## 决策

- 回执记区间：`daily_import_receipts` 增 `start_day` / `end_day`
  两列，`apply_daily_import` 在与写库同一事务内记下本次实际导入
  行的最小 / 最大 day（空导入记 ''）。区间取自行本身，不取载体
  声明区间——声明区间可能含空白天，行区间才是 double-count 风险
  的真实范围；回执与数据同事务记账的原子性（ADR-162）不受影响。
- 旧库幂等迁移：`init_db` 在 CREATE 之后查
  `PRAGMA table_info(daily_import_receipts)`，缺列时
  `ALTER TABLE … ADD COLUMN … DEFAULT ''`。旧行区间为空串，语义
  为“未知”，不是“无重叠”；此前仓库层没有任何迁移先例（只有
  CREATE IF NOT EXISTS），本轮是第一处幂等列迁移，迁移本身须可
  重复执行（测试含两次 init_db）。
- 预警纯函数 `receipt_overlap_days(incoming_days, receipt_intervals)`：
  返回（重叠天排序列表，重叠到的回执条数）；空串区间直接跳过；
  同一回执覆盖多天只计一次。Service 预览与 CLI 干跑共用同一函数，
  不再两处各写一份重叠逻辑（CLI 干跑此前是自算合并报告的重复
  实现，本轮只把重叠计算收敛到纯函数，不重构 CLI 其余重复逻辑）。
- 预览语义（Service.preview_daily_import 与 CLI daily-import
  --dry-run 同款）：新增 `overlap_days` / `overlap_receipt_count`
  两个字段；已导入文件按 no-op 计、重叠字段置空（不把“已导入”
  与“待确认的重叠”混成两条提示）；无日仓、空文件时重叠字段亦
  为空；预览本身仍不写盘、不记回执。`import_daily_detail` 透传
  预览字段，故设置页导入成功信号与 CLI 真实导入报告亦含重叠
  字段（事后可查本次导入曾预警过）。
- 设置页确认框：`CharStatsSyncSection.qml` 新增
  `pendingDailyDetailOverlapText`，预览处理器由 `data.overlap_days`
  拼预警文案（超 20 天截断并注明天数），确认框内以独立 Text 行
  展示；已导入文件提前返回时清空该属性，防止旧预警残留到下一
  次确认框。回执列表（Phase 16/17 的只读查看）透传区间字段，但
  本轮不在回执查看界面加区间列——预警的落点是导入确认框，不是
  回执浏览，范围到此为止。

## 不做的事（有意不做，勿当成遗漏补做）

- 不拦截导入：重叠预警只是提示。回执不记设备来源，无法区分
  “另一台设备的正常数据”（加法合并本就是期望行为）与“同一设
  备的重复导出”（会 double-count），拦截任何一类都会误伤另一
  类；最终决定权在用户确认框。
- 不做多设备水位同步：本轮仍无设备维度、无设备间水位比较、无
  冲突解决——重叠预警不是水位同步的降级版，两者不得混称；设备
  维度增量口径的决策阻塞（ADR-185）至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改合并语义、指纹算法、载体格式：指纹仍只由条目集算出；
  加法合并仍是 add() / SQL 同款语义；已导入文件的 no-op 护栏
  原样保留。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点（update_checker
  的 httpx 代理环境解析、ui_probe 环境类），本轮新增失败为 0，
  不借机扩大范围。
- 不重构 CLI 干跑的其余重复逻辑：CLI 与 Service 的合并报告计算
  仍各算一份（历史遗留），本轮只收敛重叠计算。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase23_part1_daily_import_overlap.py`
  16 项（纯函数 4 项、仓库 3 项、Service 预览 5 项、QML 静态契约
  1 项、CLI 2 项、ADR 1 项）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2453 通过 / 26 失败 / 3 错误、跳过 0 项（较 Phase 22
  收口的 2437 通过恰好 +16，等于本轮新增的 16 项测试）；失败与
  错误节点 29 项 vs 基线 34 项，按节点比对新增失败为 0，29 项
  全部是基线已有节点，基线另有 5 项现已通过（ui_probe 隔离 /
  冒烟 / 场景自检类，与 ADR-185–187 的收口比对一致）；唯一类别
  变化的节点仍是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
  问题，与本轮改动无关。

## 后续

- Phase 23-part1 完成；导入侧“区间重叠”至此从“悄悄合并”变为
  “预览明示、用户确认”。下一轮候选仍是 Phase 23-part2 收口门禁
  （把本轮不变量固化为收口测试），或在用户决策后启动多设备水位
  同步、52dazi 官方格式——两者在决策到达前均不擅自立项。
