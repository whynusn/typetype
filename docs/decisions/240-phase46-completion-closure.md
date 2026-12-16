# ADR-240: Phase 46-part2——Phase 46 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 46 只有 part1（ADR-239：薄弱字卡片总耗时展示——
Phase 45 起 Worker 载体已含 totalMs，Adapter / Bridge / 页面
模型原样透传，本轮只补展示：卡片新增 totalMs 属性，第二行
错误率之后显示“总耗时 %1 ms”（缺失以 0 兜底），页面委托
补 model.totalMs 接线，后端生产代码零改动；卡片高 72、
字宽 48、错误率阈值、首行与进度条、排序与权重、练习材料
生成均不动；页面注释合并一行后仍为 100 行预算内）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 46 完成。编号说明：Phase 46 的 ADR
是连续的——239（part1），本收口为 240。

## 决策

- 宣告 Phase 46 完成：薄弱字卡片至此在 Worker 载体、
  卡片展示与页面接线三路之外，已有总耗时同口径展示
  ——Worker 载体键集恰九项，且 totalMs 紧跟 avgMs → 同均速
  不同总投入的两字在卡片总耗时上不再同高 → totalMs 是
  Phase 45 的原值取整 1 位展示值、非平均值反推（6 次 /
  300.12ms 鉴别例：avgMs 取整 50.0ms，反推 300.0ms，原值
  取整 300.1ms）→ 空载体为空、顺序与排序方式原样透传
  （Worker 不排序，只透传 Service 顺序）→ 卡片七属性恰为
  ch / errorCharCount / charCount / avgMs / totalMs /
  errorRate / lastSeen，totalMs 在 avgMs 之后 → 卡片第二行
  位置固定：错误率之后、lastSeen 之前，缺失以 0 兜底 →
  卡片布局原样不动（高 72、字宽 48、错误率阈值 >20 严重 /
  >10 注意、首行已打次数与平均耗时、进度条只读错误率）→
  页面仍为 100 行、只持有排序状态、薄弱字模型与桥接接线，
  委托接线顺序为 avgMs → totalMs → errorRate，模型载入
  仍为 clear 后逐条 append 原样透传 → 页面练习材料生成
  接线与 EmptyState 文案原样不动。
- 收口门禁 `tests/test_phase46_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-239 与 ADR-240 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  Worker 载体键集恰九项：ch / charCount / errorCharCount /
  errorRate / avgMs / totalMs / minMs / maxMs / lastSeen，
  且 totalMs 紧跟 avgMs；
  同均速不同总投入：两字平均耗时同为 100.0ms，总投入
  1000ms 与 500ms 不同——平均耗时同高，卡片总耗时一高一低；
  原值取整口径：6 次 / 300.12ms 鉴别例，原值取整 300.1ms，
  不是 avgMs 反推的 300.0ms；
  空载体为空、顺序原样透传、排序方式与权重对象原样透传；
  卡片七属性恰为上述七项，totalMs 在 avgMs 之后；
  卡片第二行位置：错误率之后、lastSeen 可见性之前，缺失
  以 `(totalMs || 0)` 兜底；
  卡片布局原样不动：高 72、字宽 48、错误率阈值、首行文案、
  进度条只读错误率；
  页面仍为 100 行、委托接线顺序 avgMs → totalMs →
  errorRate，页面不持有卡片本体（不含 InfoBadge /
  ProgressBar / Frame / 首行文案 / 总耗时文案）；
  页面模型载入仍为 clear 后逐条 append 原样透传；
  页面练习材料生成接线与 EmptyState 文案原样不动。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、分桶、权重、min_count：条目总耗时是只读加法
  展示，不参与排序键与达标判定。
- 不改薄弱字练习材料与明细：生成器 / Breakdown 只读既有
  字段，本轮不给它们加总耗时。
- 不给卡片加导出或新配置：薄弱字页无导出入口，不新增
  导出校验、配置键与命令参数。
- 不改首行与进度条：首行已满三项，进度条只读错误率，
  加法字段不进图、不进首行。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase46_closure.py` 11 项
  （ADR 门禁 2 项 + Worker 载体不变量 3 项 + 卡片与页面
  展示面 6 项）与既有 Phase 46-part1、Phase 5 收口、
  薄弱字页、弱练习链路、Phase 45-part1、Phase 45 收口
  组合计 69 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3061 通过 / 26 失败 / 3 错误，失败与错误节点 29 项
  按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动；test_every_scenario_passes 由基线
  ERROR 变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL
  环境问题，与本轮改动无关）。

## 后续

- Phase 46-part1 完成；Phase 46 已收口完成：薄弱字卡片
  至此在 Worker 载体、卡片展示与页面接线三路之外，有
  总耗时同口径展示：同均速不同总投入的两字在卡片上
  不再同高。下一次卡片属性、第二行位置或页面接线漂移时，
  报红的是本轮测试，而不是悄悄把平均值当成总量或把
  总耗时塞进首行与进度条。
- 至此，累计报告 totals 与条目、单日榜单 totals 与条目、区间
  榜单 totals 与条目、双区间对比 totals 与条目、实体级
  to_dict()、薄弱字卡片均已下发总耗时并逐 Phase 收口完成；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
