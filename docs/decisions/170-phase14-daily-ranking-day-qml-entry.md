# ADR-170: Phase 14-part1——指定日期按日单字榜单设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 13 已收口（ADR-169），设置页按日链路完整。但按日链路
仍留一个 Phase 9-part3（ADR-155）有意留下的缺口：设置页榜单卡
只给今日入口，指定某日只能走 CLI `daily-ranking --day`。
实地核查发现缺口只在 QML 一层：Adapter 的
`buildDailyCharRanking` / `exportDailyCharRanking` 与 Bridge 槽
自 Phase 9 起就接受显式日期（空串即今天，非法日期发 failed
信号、不抛异常），Service 与纯领域口径也早已支持任意日期；
QML 把 `""` 写死在今日按钮调用里，是唯一拦路处。
本轮不新增任何后端口径与统计口径，只把已有的日期参数接到
设置页，构成 Phase 14 的第一个里程碑。

## 决策

- `CharStatsSyncSection.qml` 同一榜单卡内新增日期行：标签
  “日期” + `TextField`（`dailyRankingDayTextField`，占位文案
  `YYYY-MM-DD，留空为今天`），与新增的指定日查看 / 导出按钮
  两枚；今日查看 / 导出按钮与调用原样保留。
- 指定日按钮调用时传 `dailyRankingDayTextField.text.trim()`：
  首尾空白由 QML 侧清掉，空串语义与今日按钮一致（Adapter
  空串即今天）；非法日期不由 QML 预判，交由 Adapter 既有
  校验发 failed 信号，走既有 Failed 处理器（清空旧榜单展示、
  只改状态行），不改库、不写盘。
- 指定日复用同一 Loaded / Failed / Exported / ExportFailed
  处理器与同一展示区（总量行首字段即 Loaded payload 的
  `day`，所查日期一目了然；柱状图与文本明细共享同一门控）。
  后端、Bridge、处理器、SettingsPage、qmldir 一行未动。
- 旧有注释“QML 只给今日入口”随本轮失效，同步改写为
  Phase 14-part1 说明；ADR-155 的“指定日走 CLI”不再是
  唯一路径，但 CLI 口径本身一行未动。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase14_part1_daily_ranking_day.py`
  （经 Adapter 的指定日只取当日行、他日行不泄漏、空日发空榜
  loaded、非法日期发 failed 且不写盘、指定日导出文件 day 字段
  与总量与 CLI 口径一致、QML 日期框与指定日按钮与 trim 调用
  静态契约、今日按钮与调用原样保留、SettingsPage 与 qmldir
  零改动、ADR-170 存在）+ 既有按日榜单两组
  （`test_phase9_daily_ranking.py`、`test_phase9_daily_export.py`）
  全过，证明今日路径未被新入口破坏。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）：
  2273 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项；逐项比对新增失败为 0，唯一类别变化
  的节点是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为 13 个 app 场景
  全部装配失败 `InvalidURL: Invalid port: ':1]'`，与本轮改动
  无关——本轮只改设置页榜单卡 QML、新增测试与文档，零后端
  改动，且在干净树（stash 本轮全部改动后）重跑同一测试
  同样失败，故属既有环境性失败，不计为本轮新增失败；
  其余失败与错误节点均为基线已有项。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做趋势卡的日期区间选择：趋势卡已有最近 N 天窗口，
  指定日榜单只补榜单卡的缺口，不顺手扩趋势卡。
- 不做 QML 侧日期预校验与日期选择器：非法日期已有 Adapter
  校验 + Failed 处理器兜底，QML 不再造第二套校验口径。
- 不改榜单口径（top_n / min_count / 三榜 / 分桶）、载体格式、
  快照 / 水位 / 账本语义；不碰 main 分支与另外两仓
  （open-typing-texts / ott-source-hub）。
- 不做多设备水位同步：仍属后续候选，立项时须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把账本说成水位同步。
- 不碰 52dazi 官方格式：仍待用户决策（见 MEMORY 阻塞项），
  不擅自实施。

## 后续

- Phase 14-part1 完成；设置页按日榜单至此今日与指定日双入口
  齐全（查看与导出各两路）。
- 多设备水位同步仍属下一阶段候选；官方（52dazi）格式迁移
  仍被用户决策阻塞。
