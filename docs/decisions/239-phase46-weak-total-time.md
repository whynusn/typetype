# ADR-239: Phase 46-part1——薄弱字卡片总耗时展示

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 45（ADR-237 / ADR-238）把 totalMs 补到了实体级
`to_dict()`，并明确把薄弱字页展示留作后续候选——当时未做，
理由是须单独评估页面信息密度，而非载体缺字段。实地核对确认
载体早已就绪：`WeakCharsQueryWorker._query` 直接返回
`CharStat.to_dict()`，Adapter `_on_weak_chars_loaded` 与 Bridge
转发均原样透传 dict 列表，页面 `weakCharsModel.append(data[i])`
后模型角色已含 totalMs，卡片只是从未声明、从未展示它。
于是同均速不同总投入的两字在薄弱字卡片上仍只看得到相同的
平均耗时，无法从卡片本身读出单字总投入；与 Phase 43 / 45 的
条目缺口同款，只是位置在薄弱字页展示层。

信息密度评估（本轮单独评估的结论）：卡片首行已有徽章、
“已打 N 次”、“平均 X ms”三项，再加一项会拥挤；第二行只有
“错误率: X%”、一段填充与 lastSeen，中间有填充 slack，且
卡片高度 72 固定、两行结构已定——总耗时放第二行错误率之后、
lastSeen 之前，不增行高、不动首行、不碰进度条，是密度代价
最小的落点。薄弱字页无导出入口，故本轮无导出校验可纳管；
排序与权重逻辑与 totalMs 无关，排序键原样不动。

## 决策

- 卡片口径：`WeakCharsCharCard` 新增 `property real totalMs: 0`，
  位置在 avgMs 之后（与 `to_dict()` 键序 avgMs → totalMs 同款
  相邻关系）；第二行错误率文本之后新增
  `qsTr("总耗时 %1 ms").arg(totalMs || 0)`，缺失时以 0 兜底
  （与设置页两卡 `(e.totalMs || 0)` 同款写法，旧载体缺字段时
  不显示空白 / NaN）。totalMs 是 Phase 45 的原值取整 1 位展示值，
  卡片只读展示，不参与排序、权重与练习材料生成。
- 页面接线：`WeakCharsPage` 委托新增 `totalMs: model.totalMs`，
  位置在 avgMs 与 errorRate 之间（与卡片属性序一致）；页面
  仍只持有排序状态、薄弱字模型与桥接接线，不持有卡片本体。
  行数预算：页面原为 100 行整（Phase 5 收口门禁上限），新增
  接线一行后须省回一行——本轮把卡片区块的两行注释合并为一行
  （含义与 Phase 4-part37 引用原样保留，另注 Phase 46-part1
  补 totalMs 接线），页面仍为 100 行，门禁不放宽。
- 后端零改动：Worker / Adapter / Bridge / Service / 仓库 /
  排序 / 权重 / 练习材料生成均不动；本轮新增的只是卡片展示
  与页面接线，载体口径 Phase 45 已定，不重定 totalMs 语义。
- 其余原样不动：卡片高 72、字宽 48、错误率阈值（>20 严重、
  >10 注意）、首行文案、进度条（只读错误率）、EmptyState
  文案、重载逻辑（取前 10 条、weighted 传权重对象）均不动；
  快照与明细载体继续用原始字段往返，与本轮展示值无关。

## 不做的事（有意不做，勿当成遗漏补做）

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
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增
  失败为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase46_part1_weak_total_time.py`
  与既有薄弱字页、Phase 5 收口、排序、弱练习链路、Phase 45-part1、
  Phase 45 收口组合计 68 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3050 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动：ui_probe 隔离与场景自检类节点；
  其中 test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，但根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关——Phase 45 全量已记录同款翻转）。
