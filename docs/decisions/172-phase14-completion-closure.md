# ADR-172: Phase 14 完成宣告——指定日按日入口收口（Phase 14-part3）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 14 自 part1（ADR-170）起，把 Phase 9 留下的两处对称缺口
逐一补上：part1 补榜单卡——设置页榜单卡只给今日入口，指定某日
只能走 CLI `daily-ranking --day`；part2（ADR-171）补趋势卡——
设置页趋势窗口恒锚定今天，查过去某日截止的窗口只能走 CLI
`daily --start/--end`。part2 之后，设置页按日两卡均已今日与
指定日双入口齐全：榜单卡今日 / 指定日查看与导出各两路，趋势卡
今日窗口 / 截止日窗口查看与导出各两路。本轮不再新增组件与统计
口径：实地审计 Phase 14 的既定范围是否全部落地，把收口不变量
固化为自动化门禁，并宣告 Phase 14 完成；未完成或有意不做的项
如实列在“不做 / 后续”中，不以宣告掩盖。

编号说明：Phase 14 的 ADR 是连续的——170（part1）、171
（part2），本收口为 172。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part2 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---:|
| part1 | 设置页同一榜单卡内新增日期框 `dailyRankingDayTextField`（占位 `YYYY-MM-DD，留空为今天`）与指定日查看 / 导出按钮，传 `text.trim()` 复用既有 Adapter / Bridge / 处理器与展示区；今日按钮与调用原样保留，后端、Bridge、处理器、SettingsPage、qmldir 一行未动 | 170 |
| part2 | Adapter `buildDailyTrend` / `exportDailyTrend` 接受可选截止日 `end_day`（空串即今天，区间为 [end_day - (days - 1), end_day]，非法发 failed / exportFailed 信号、不写盘）+ Bridge 增 `(int, str)` / `(str, int, str)` 重载（旧重载原样保留）+ 设置页同一趋势卡内新增截止日期框 `dailyTrendEndDayTextField` 与截止日查看 / 导出按钮，复用同一信号、处理器、展示区与三张趋势图；今日窗口按钮与调用原样保留，SettingsPage 与 qmldir 零改动 | 171 |

### 2. 两卡指定日对称闭环：同一批日行，互不泄漏

收口门禁 `tests/test_phase14_closure.py` 用真实 SQLite 库、同一批
固定日期行（2026-10-20 的 10 次 1 错、2026-10-25 是 5 次 3 错、
2026-10-30 的 100 次 0 错）经 Adapter 跑通对称闭环，而非只断言
文件存在：指定日榜单查 2026-10-25 只含当日行（总量 5 次，不是
105 次）；截止日趋势查 7 天窗口 [2026-10-19, 2026-10-25] 只含
2026-10-20 与 2026-10-25 两天（总量 15 次），2026-10-30 的行
不得漏进任一结果；指定日榜单导出文件 day 字段与截止日趋势导出
文件 start_day / end_day 与查看 payload 一致。空白日期在两卡仍
等价今天（榜单 day 与趋势 end_day 均为当日），今日入口未被指定日
入口破坏。

### 3. 界面表面与失败隔离不变量

- 两卡日期框、指定日按钮、今日按钮齐全，指定日调用均传
  `text.trim()`，今日调用原样保留；两卡复用各自同一 Loaded /
  Failed / Exported / ExportFailed 处理器与同一展示区与门控
  （`visible: dailyRankingLoaded` / `visible: dailyTrendLoaded`），
  未另起新卡；SettingsPage 与 qmldir 零改动。
- 非法日期失败隔离：两卡非法日期各发一路 failed / exportFailed，
  不发 loaded / exported，不写盘；失败走既有 Failed 处理器，不改库。
- 无记录的指定日不是失败：榜单发空榜 loaded（见 ADR-170），趋势
  窗口内无记录的天不补 0、不进列表（见 ADR-171）；调用方不得把
  “空榜 / 空窗口”读成“日期非法”。
- Phase 13 账本卡与 Phase 12 守卫入口未被收口破坏：本轮零生产代码
  与 QML 改动，只新增收口门禁测试、收口 ADR 与 ARCHITECTURE.md
  同步。

## 决策

- 宣告 Phase 14 完成：指定日期按日单字榜单设置页入口与按日趋势
  截止日设置页入口全部落地且收口门禁通过；设置页按日两卡至此
  今日与指定日双入口齐全（查看与导出各两路）。
- 本轮不改纯领域 / Service / Adapter / Bridge / CLI 一行，不改
  SettingsPage，不改两卡日期框与按钮本身；只新增收口门禁测试、
  收口 ADR 与 ARCHITECTURE.md 同步。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase14_closure.py`
  （三轮 ADR 存在、指定日榜单与截止日趋势对称闭环与导出口径、
  空白日期等价今天、两卡非法日期失败隔离与零写盘、两卡日期框与
  指定日 / 今日按钮与处理器与门控静态契约、SettingsPage 与
  qmldir 零改动）+ 既有 Phase 14-part1 组 + Phase 14-part2 组全过，
  证明今日路径未被收口破坏。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）：
  2289 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项；逐项比对新增失败为 0，唯一类别变化
  的节点是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为 13 个 app 场景
  全部装配失败 `InvalidURL: Invalid port: ':1]'`，与本轮改动
  无关——本轮零生产代码与 QML 改动，且与 Phase 14-part1
  记录的同一既有环境性失败同款（part1 已在干净树重跑证实），
  其余失败节点均为基线已有项。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做起止双日期区间选择：趋势卡的语义仍是“截至某日的最近 N 天”，
  不是任意 [start, end]；任意区间仍走 CLI daily --start/--end（见
  ADR-171）。
- 不做 QML 侧日期预校验与日期选择器：非法日期已有 Adapter 校验 +
  Failed 处理器兜底，QML 不再造第二套校验口径（见 ADR-170、171）。
- 不改榜单与趋势口径（top_n / min_count / 三榜 / 分桶、日总量聚合、
  无记录天不补 0、罚时口径）、载体格式、快照 / 水位 / 账本语义；
  不碰 main 分支与另外两仓（open-typing-texts / ott-source-hub）。
- 不做多设备水位同步：仍属后续候选，立项时须先定设备维度的增量
  口径（ADR-131 的原话至今有效），不得把账本说成水位同步。
- 不碰 52dazi 官方格式：仍待用户决策（见 MEMORY 阻塞项），不擅自
  实施。

## 后续

- Phase 14 完成；设置页按日链路至此完整（趋势查看 → 趋势图 →
  榜单查看 → 榜单图 → 两路导出 → 按日明细传输 → 守卫导出 + 放行 →
  账本列表查看 → 两卡今日与指定日双入口）。
- 多设备水位同步仍属下一阶段候选；官方（52dazi）格式迁移仍被
  用户决策阻塞。
