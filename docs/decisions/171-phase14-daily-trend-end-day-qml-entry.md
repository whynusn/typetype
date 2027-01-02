# ADR-171: Phase 14-part2——按日趋势截止日设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 14-part1（ADR-170）补上了榜单卡的指定日缺口，但趋势卡
仍留一个对称缺口：设置页趋势窗口恒锚定今天（最近 N 天），查
过去某日截止的窗口只能走 CLI `daily --start/--end`。实地核查
发现缺口不在统计口径：Service.daily_totals 自 Phase 9-part1
起就接受任意 [start_day, end_day] 闭区间，纯领域 check_day /
check_day_range 早已严格校验 YYYY-MM-DD；Adapter 的
buildDailyTrend / exportDailyTrend 与 Bridge 槽把 end 写死为
`date.today()`，QML 只有天数 SpinBox，是唯一拦路处。本轮把
已有的截止日参数接到设置页，构成 Phase 14 的第二个里程碑；
与 part1 的“只补 QML”不同，本轮后端签名确实扩展了一参，
因为趋势此前从未接受过截止日（榜单自 Phase 9 起就接受 day）。

## 决策

- Adapter：`buildDailyTrend(days, end_day="")` 与
  `exportDailyTrend(path, days, end_day="")` 接受可选截止日：
  空串或 None 即今天，非空复用纯领域 `check_day` 严格校验
  （YYYY-MM-DD，长度 10 位，非法月份/日期拒绝），区间为
  [end_day - (days - 1), end_day]；天数校验（1–365）顺序在前，
  截止日非法发 failed / exportFailed 信号、不抛异常、不写盘。
  Loaded / Exported payload 的 start_day / end_day 即本次区间，
  days 列表仍只含窗口内有日行的天，不补 0。
- Bridge：`buildCharStatsDailyTrend` 增 `@Slot(int, str)`、
  `exportCharStatsDailyTrend` 增 `@Slot(int, str)`、
  `exportCharStatsDailyTrendTo` 增 `@Slot(str, int, str)`；
  旧单参 / 双参重载原样保留，单参调用语义与既往完全一致
  （缺省截止日即今天）。对话框槽把面板截止日透传给直写槽。
- `CharStatsSyncSection.qml` 同一趋势卡内新增截止日期行：
  标签“截止日期” + `TextField`（`dailyTrendEndDayTextField`，
  占位文案 `YYYY-MM-DD，留空为今天`），与新增的截止日查看 /
  导出按钮两枚；今日窗口查看 / 导出按钮与调用原样保留。
  指定日按钮调用时传 `dailyTrendEndDayTextField.text.trim()`：
  首尾空白由 QML 侧清掉，空串语义与今日窗口按钮一致；非法
  日期不由 QML 预判，交由 Adapter 既有校验发 failed 信号，
  走既有 Failed 处理器（清空旧趋势展示、只改状态行），不改库、
  不写盘。截止日复用同一 Loaded / Failed / Exported /
  ExportFailed 处理器与同一展示区（含三张趋势图，Loaded
  payload 的 start_day / end_day 即所查区间，一目了然）。
  后端、处理器、SettingsPage、qmldir 一行未动。
- 既有测试的两处字面转发断言随签名扩展同步更新
  （`test_phase9_daily_trend_qml.py` 的 buildDailyTrend 转发、
  `test_phase9_daily_export.py` 的 exportDailyTrend 转发，意图
  不变：Bridge 转发给 Adapter）；其余既有趋势测试一行未动。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase14_part2_daily_trend_end_day.py`
  （经 Adapter 的截止日窗口只含窗口内天、截止日之后的行不泄漏、
  空截止日等价今日窗口且旧单参调用同一语义、非法截止日发
  failed / exportFailed 且不写盘、截止日导出文件 start_day /
  end_day 与 days 列表一致、QML 截止日期框与截止日按钮与
  trim 调用静态契约、今日窗口按钮与调用原样保留、Bridge /
  Adapter 接受截止日静态契约、SettingsPage 与 qmldir 零改动、
  ADR-171 存在）+ 既有趋势两组
  （`test_phase9_daily_trend_qml.py`、`test_phase9_daily_export.py`）
  + Phase 14-part1 组全过，证明今日窗口路径未被新入口破坏。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）：
  2282 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点 29 项
  vs 基线 34 项；逐项比对新增失败为 0，唯一类别变化的节点
  是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为 13 个 app 场景
  全部装配失败 `InvalidURL: Invalid port: ':1]'`，与本轮改动
  无关——本轮不碰场景装配与真机启动链路，且与 Phase 14-part1
  记录的同一既有环境性失败同款（part1 已在干净树重跑证实），
  其余失败与错误节点均为基线已有项。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做起止双日期区间选择：趋势卡的语义仍是“截至某日的
  最近 N 天”，不是任意 [start, end]；任意区间仍走 CLI daily
  --start/--end，QML 不再造第二套区间口径。
- 不做 QML 侧日期预校验与日期选择器：非法日期已有 Adapter
  校验 + Failed 处理器兜底，QML 不再造第二套校验口径。
- 不改趋势口径（日总量聚合、无记录天不补 0、罚时口径）、
  载体格式、快照 / 水位 / 账本语义；不碰 main 分支与另外两仓
  （open-typing-texts / ott-source-hub）。
- 不做多设备水位同步：仍属后续候选，立项时须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把账本说成水位同步。
- 不碰 52dazi 官方格式：仍待用户决策（见 MEMORY 阻塞项），
  不擅自实施。

## 后续

- Phase 14-part2 完成；设置页按日趋势至此今日窗口与截止日
  窗口双入口齐全（查看与导出各两路），与榜单卡的今日 /
  指定日双入口对称。
- 多设备水位同步仍属下一阶段候选；官方（52dazi）格式迁移
  仍被用户决策阻塞。
