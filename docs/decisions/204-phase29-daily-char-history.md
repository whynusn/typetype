# ADR-204: Phase 29-part1——按日明细单字历史轨迹

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 28 收口后（ADR-203），按日明细已有区间汇总（ADR-193）、
区间单字榜单（ADR-198）与双区间对比（ADR-201）：三者回答的
都是区间聚合问题——“区间内总量如何、谁最弱、后一区间比前一
区间好还是差”。缺的是单字纵向问题：“某弱字每天怎么变”。
区间榜单只能给出某字在整个区间的聚合错误率，练了三天、某天
突然恶化与全程平稳恶化在榜单里长得一模一样，复盘时无法定位
拐点。本轮补这一块：纯领域 + Service + CLI 三层落地单字逐日
轨迹，设置页 QML 入口属 part2 候选。
编号说明：Phase 29 的 ADR 从 204 起，本 part1 为 204。

## 决策

- 纯领域 `build_daily_char_history(rows, char, start_day, end_day)`
  （`char_daily_report.py`）：只读纯函数，不读库、不写库。
  同一 (day, char) 的多行先加法聚合（与日表合并语义一致：
  计数 / 错误数 / 总耗时相加，min 按“忽略 0 取最小”合并，
  max 取最大），再按自然日历逐日展开为 series。
- series 覆盖区间内每一天（含无记录的天），按 day 升序；无记
  录的天以 charCount / errorCharCount 均为 0、errorRate / avgMs /
  minMs / maxMs 均为 0.0、hasRecord 为 False 占位——连续横轴
  不断档，且“某天没练”与“练了但全对 / 全错”可区分；有记录
  的天 errorRate / avgMs / minMs / maxMs 保留 1 位小数，口径与
  DailyCharStat.to_dict 一致（零击键时为 0.0）。
- totals 为该字在区间内的聚合（与区间榜单跨日加法同款），不
  受任何 min_count 门槛影响——轨迹不设进榜门槛，练 1 次的字
  也有轨迹；days_in_range 按自然日历算（含无记录的天），另给
  days_with_records / days_without_records 与首末记录日
  first_record_day / last_record_day（无记录时为 None）。
- 区间外行与其他字的行一律不计入；无记录的区间不是错误：
  series 全为占位行、totals 全 0、首末记录日为 None。
- 参数校验：char 须为恰好一个字符，区间须为合法闭区间，
  否则 ValueError；不改动任何输入行。
- Service `daily_char_history(char, start_day, end_day)`
  （`char_stats_service.py`）：先 flush 再读日表（与
  daily_range_summary 同款理由——会话内未落库的当日击键也必须
  计入本字轨迹）；日仓缺失时返回该字该区间的空轨迹（占位
  series + 零 totals），不抛异常；只读，不写库、不改快照、
  不记账、不记回执、不推进任何水位。
- CLI `daily-char-history --char 字 --start 日 --end 日`
  （`scripts/char_stats_sync.py`）：三参数均为必填（轨迹无缺省
  语义：缺省取“全部有记录的天”无法定义单字区间端点，且单字
  必须显式指定）；char 非单字、日期非法或写失败时返回码 2
  且不写输出文件；无记录的区间输出占位轨迹，不是错误；口径
  与 Service daily_char_history 同源。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做设置页 QML 入口：Adapter / Bridge / 设置页卡片一行未动，
  属 part2 候选；本轮不新增任何 QML 组件、不画折线图——
  series 的连续横轴与 hasRecord 占位已为后续折线图留好形状，
  但画图本身不在本轮范围。
- 不给轨迹加 min_count 门槛：榜单防单样本噪声的门槛不适用于
  轨迹——用户点名查某字时，练 1 次也应看到那 1 次，不应被
  门槛吞掉整条轨迹。
- 不改载体 / 合并 / 账本 / 回执：轨迹是纯本机只读聚合，不含
  设备维度，不比较水位，不做冲突解决。
- 不做多设备水位同步：ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase29_part1_daily_char_history.py`
  12 项（纯领域 4 + Service 4 + CLI 4）；与既有 Phase 25-part1、
  Phase 27-part1、Phase 28-part1、part2、收口组合计 80 项全过；
  改动文件 ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2640 通过 / 26 失败 / 3 错误（较 Phase 28-part3 恰好
  +12，即本轮新测试），失败与错误节点共 29 个，按节点身份全部
  落在基线 34 个节点之内，新增失败 0；另有 5 个基线节点本轮通过。
  其中 test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，属同一节点的结果形态变化，根因为 InvalidURL 环境性
  错误，与本轮改动无关。

## 后续

- Phase 29-part1 完成；“单字历史轨迹”至此在领域 + Service +
  CLI 三层落地且只读口径与区间榜单同源：下一次轨迹口径、
  占位天语义或 CLI 参数漂移时，报红的是本轮测试，而不是悄悄
  断档或吞掉单样本轨迹。
- part2 候选：设置页单字轨迹卡（字输入框 + 起止日期框 +
  查看 / 导出，复用 Phase 10 折线图形状时须先定占位天在折线
  上的画法——断点还是零点，本轮有意不定）。
