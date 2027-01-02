# ADR-199: Phase 27-part2——按日明细区间单字榜单设置页入口（查看 + 导出）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 27-part1（ADR-198）只落地了区间单字榜单的领域 +
Service + CLI：用户须切 CLI 才能看任意区间的弱字三榜。
区间汇总已在设置页查看与导出双全（ADR-194 / 196 /
197），区间榜单却仍无设置页入口，两者不对称。本轮补齐
这一环：把 CLI daily-range-ranking 接到设置页，查看与导出
同轮落地（不再拆成两轮——查看卡与导出槽共用同一 Adapter
方法与同一 Service 口径，拆轮只会多一次收口成本）。

编号说明：Phase 27 的第二个里程碑为 199；Phase 27 收口
门禁属后续轮次。

## 决策

- Adapter `loadDailyRangeRanking(start_day, end_day, top_n=10,
  min_count=5)`：直通 `CharStatsService.daily_range_ranking`
  （先 flush 再读日表，会话内未落库的当日击键也计入），
  成功发 `charStatsDailyRangeRankingLoaded`（完整榜单 dict，
  与 CLI daily-range-ranking 同口径），无服务或参数非法发
  `charStatsDailyRangeRankingFailed`；日仓缺失时 Service 退化
  为空榜，仍发 loaded，不读成“无日仓”。
- Adapter `exportDailyRangeRanking(start_day, end_day, path,
  top_n=10, min_count=5)`：导出时重新经 Service 先 flush 再
  聚合（不是上次查看的缓存 payload），文件内容即完整榜单
  dict（与 CLI daily-range-ranking --out 逐项一致，indent=2
  JSON + 末尾换行）；成功发 exported（path / start_day /
  end_day / top_n / min_count / totals 摘要），失败发专用
  exportFailed（不复用查看侧 Failed，以免导出失败清空已
  展示榜单）。导出前校验榜单结构（totals / 三榜 / 分桶缺
  失发“榜单损坏”，不写盘）。
- Bridge：四路信号同名转发；槽 `loadCharStatsDailyRangeRanking`
 （str, str / str, str, int, int 两档）、对话框槽
  `exportCharStatsDailyRangeRanking`（缺省
  char-stats-daily-range-ranking.json）与直写槽
  `exportCharStatsDailyRangeRankingTo`（str, str, str /
  str, str, str, int, int 两档），对话框样式与区间汇总导出
  一致，用户取消时不调用 Adapter、不发信号。
- QML：区间汇总卡后新增“区间单字榜单”卡（起止日期框 +
  榜单字数 / 最低次数 SpinBox，缺省 10 / 5，与 CLI 缺省一致
  + 查看 / 导出按钮，不设确认对话框——榜单是只读查看，
  导出是本地写盘，无写库副作用需要二次确认）。展示区放
  卡片外（与今日榜单展示区同款全宽布局）：Phase 10
  DailyRankingBarChart 三张在前（最弱 errorRate / 最慢
  avgMs / 练得最多 charCount，各一图一轴，不合图、不双轴）、
  文本明细在后（区间 totals 含覆盖天数 + 三榜文案 + 分桶），
  共享 dailyRangeRankingLoaded 门控与同一 Loaded payload；
  空榜文案取本卡最低次数（新增
  `_formatDailyRangeRankingEntries`，不用今日榜单的
  dailyRankingMinCountShown，以免两卡参数不同时文案串位）。
  失败清空展示区、只改本卡状态行；导出成功与失败只改
  状态行、不碰已展示榜单、不碰区间汇总卡状态。
- Phase 10 静态契约测试随之收窄（非放宽）：Section 此前
  全文件恰为 3 份 DailyRankingBarChart，本轮新增第二组
  区间榜单图后全文件为 6 份，原“全文件计数 == 3 且前三份
  即今日三榜”的断言不再成立。两处测试
  （test_phase10_daily_ranking_bar_chart /
  test_phase10_closure 的榜单图顺序测试）改为在
  visible: dailyRankingLoaded 门控展示区内断言今日三榜
  顺序、量纲与条目来源，今日三榜契约本身未变；区间榜单
  图的顺序与门控由本轮新测试静态断言。

## 不做的事（有意不做，勿当成遗漏补做）

- 不新增统计口径：三榜排序、分桶边界、跨日加法聚合、
  totals 字段全部复用 ADR-198，不改纯领域 / Service / CLI。
- 不改载体 / 合并 / 账本 / 回执：查看与导出均为只读，
  不写库、不记账、不记回执、不推进任何水位。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的
  main 分支，不尝试 git push（本地提交 only，沿用本任务
  硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不做多设备水位同步：榜单是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不给榜单加周 / 月快捷区间、不复用区间汇总卡的日期框
  （两卡参数独立，复用日期框会让“查看汇总后改榜单参数”
  的状态互相串位）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase27_part2_daily_range_ranking_qml_entry.py`
  12 项（Adapter 查看 6 + 导出 3 + 静态接线 3）；相关既有组
  （Phase 27-part1、Phase 25-part2、Phase 26-part1 与收口）与新组
  合计 57 项全过；Phase 10 两份契约测试收窄后与新组合计
  25 项全过。
- 改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2579 通过 / 26 失败 / 3 错误（较 Phase 27-part1 恰好
  +12，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点内，新增失败 0；另有 5 个基线节点
  本轮通过（ui_probe 隔离与场景自检类）。首轮全量曾出现
  2 项新增失败（Phase 10 两份测试的全文件图计数 == 3），
  已按上节收窄为展示区内断言后重跑，全量恢复基线一致，
  不是靠放宽断言掩盖：今日三榜顺序、量纲与条目来源断言
  全部保留在展示区内。
- test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，属同一节点的结果形态变化，根因为 InvalidURL
  环境性错误，与本轮改动无关（与 Phase 27-part1 同款）。

## 后续

- Phase 27 收口候选：领域 + Service + CLI + QML 四路同口径
  门禁，复用 Phase 26 收口写法（查看与导出同口径、导出时
  重新聚合、导出失败不清空已展示榜单、只读不记账不记回执、
  无日仓空榜查看与导出、非法区间与写盘失败零写盘、CLI
  stdout 与 --out 同口径、区间汇总卡后区间榜单卡查看 +
  导出同卡接线）。
- 多设备水位同步与 52dazi 官方格式仍被决策阻塞，本轮均不
  擅自立项。
