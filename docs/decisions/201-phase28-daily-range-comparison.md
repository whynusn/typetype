# ADR-201: Phase 28-part1——按日明细双区间对比（领域 + Service + CLI）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 27 收口后，按日链路已有“区间汇总”（总量，ADR-193 /
194 / 196 / 197）与“区间单字榜单”（区间内弱字复盘，ADR-198 /
199 / 200），但缺少两者之间的能力：两个区间的纵向对比——例如
“本周比上周练得更好还是更差、哪个字进步最大、哪个字退步
最多”。区间汇总只能各看各的总量，区间榜单只能各看各的弱字，
用户须心算差值才能回答“进步 / 退步”。本轮补齐这一环：双区间
对比，总量差与逐字错误率变化榜同源同口径。

编号说明：Phase 28 的首个里程碑为 201；设置页 QML 入口
属 part2 候选，本轮不做；Phase 28 收口门禁属后续轮次。

## 决策

- 纯领域 `build_daily_range_comparison(rows, base_start, base_end,
  compare_start, compare_end, top_n=10, min_count=5)`
  （`char_daily_report.py`）：两区间各自先出与
  `build_daily_range_summary` 同口径的汇总（base / compare，
  含区间天数 / 有记录天数 / 跨日去重字数 / 总量），再出总量差
  与逐字变化榜。totals_delta 为 compare − base：击键数 / 错误数 /
  字数为整数差，error_rate_pp 为未舍入错误率之差再保留 1 位小数
  （百分点），avg_ms 为未舍入加权平均耗时之差再保留 1 位小数；
  零击键区间的错误率 / 平均耗时按 0.0 计。逐字变化榜复用区间
  榜单的跨日加法聚合（同一字跨日计数 / 错误数 / 总耗时相加）：
  most_improved 为两区间均达标（聚合次数 >= min_count）且错误率
  下降者（delta < 0），按 delta 升序、对比区间次数降序、码点升序；
  most_worsened 对称（delta > 0，按 delta 降序、对比区间次数降序、
  码点升序）；delta 为 0 的字不进任何一榜。只在一区间出现的字
  没有可比错误率，不进两榜（其练习量仍反映在各自 totals 与
  totals_delta 里）。两区间重叠是合法的（如“本月 vs 本周”子集对比），
  不设重叠拒绝。无记录的区间不是错误：汇总全 0、两榜全空、
  差值按 0 计。参数非法（任一区间非法日期、start > end、top_n /
  min_count 非 >= 1 整数或布尔）时 ValueError。
- Service `CharStatsService.daily_range_comparison(base_start,
  base_end, compare_start, compare_end, top_n, min_count)`：先 flush
  再读日表（与 daily_range_summary 同款理由——会话内未落库的当日
  击键也必须计入对比），读区间为两区间并集（min 起始 / max 结束，
  一次取行，领域内再按区间过滤）。只读聚合，不写库、不改快照、
  不改合并语义。日仓缺失时返回两区间的空对比结构，不抛异常；
  参数非法时 ValueError。
- CLI `daily-range-comparison`（`scripts/char_stats_sync.py`）：
  四个日期均为必填（对比无缺省语义：缺省取“全部有记录的天”
  无法定义第二区间），各自先校验为合法闭区间；--top-n /
  --min-count 缺省 10 / 5；日期、top_n 或 min_count 非法、写失败时
  返回码 2 且不写输出文件；--out 与 stdout 同口径。只读：init_db
  仅在库缺日表时补建表（幂等），不改累计表、不推进水位、不记账、
  不记回执。
- QML / Adapter / Bridge 一行未动：设置页双区间对比卡、变化榜
  柱状图复用均属 part2 候选，本轮不提前占位。

## 不做的事（有意不做，勿当成遗漏补做）

- 不新增统计口径：汇总与聚合口径全部复用 ADR-193 / ADR-198，
  不改纯领域区间汇总 / 区间榜单、不改 Service 既有方法。
- 不改 QML / Adapter / Bridge 生产代码：本轮只有领域、Service
  与 CLI 脚本改动。
- 不改载体 / 合并 / 账本 / 回执：对比为只读查看，不写库、不记账、
  不记回执、不推进任何水位。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不做多设备水位同步：对比是纯本机双区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不给对比加周 / 月快捷区间、不加确认对话框（对比是只读查看，
  没有写库副作用需要二次确认）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase28_part1_daily_range_comparison.py`
  15 项（纯领域 7 项 + Service 4 项 + CLI 4 项）；改动文件
  ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2605 通过 / 26 失败 / 3 错误（较 Phase 27-part3 恰好
  +15，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点之内，新增失败为 0；另有 5 个基线
  节点本轮通过（ui_probe 隔离与场景自检类）。其中
  test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，属同一节点的结果形态变化，根因为 InvalidURL
  环境性错误，与本轮改动无关（与 Phase 27 各轮同款）。

## 后续

- Phase 28-part2 候选：设置页区间对比卡（Adapter + Bridge + QML
  卡片，复用 Phase 10 榜单柱状图组件形态展示变化榜），与 CLI
  daily-range-comparison --out 同口径。
- Phase 28 收口候选：领域 + Service + CLI + QML 四路同口径
  门禁，复用 Phase 27 收口写法。
- 多设备水位同步与 52dazi 官方格式仍被决策阻塞，本轮均不
  擅自立项。
