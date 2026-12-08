# ADR-157: Phase 9 完成宣告——按日字符统计收口（Phase 9-part5）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 9 自 part1（ADR-153）起，把字符统计从“累计值”做成
“按日可复盘”：part1 落日粒度记录（实体 + 日协议 + 日表 +
Service 跟随 flush + 按天汇总 + CLI daily），part2 接到设置页
（按日趋势查看），part3 补今日单字榜单（纯领域按日榜单 +
Service + CLI daily-ranking + 设置页今日榜单卡片），part4 补
两路设置页导出（系统保存对话框 + 直写路径槽 + 导出失败专用
信号）。part4 之后，设置页按日链路已完整：记录 → 趋势查看 →
榜单查看 → 两路导出，CLI 仍保留为程序化与指定日路径。本轮
不再抽取新子系统：实地审计 Phase 9 的既定范围是否全部落地，
把收口不变量固化为自动化门禁，并宣告 Phase 9 完成；未完成
或有意不做的项如实列在“不做 / 后续”中，不以宣告掩盖。

编号说明：Phase 9 的 ADR 是连续的——153（part1）、154（part2）、
155（part3）、156（part4），本收口为 157。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part4 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---:|
| part1 | 新实体 DailyCharStat（累积语义与 CharStat 逐字一致）+ 独立日协议 CharDailyStatsRepository + SQLite 新表 char_daily_stats（主键 (day, char)，加法合并：计数与总耗时相加、min 忽略 0 取最小、max 取最大）+ CharStatsService 跟随 flush 落库（生产装配零改动、无日仓旧替身静默降级）+ 纯领域按天汇总 build_daily_totals + CLI daily 子命令（--start / --end，非法返回码 2） | 153 |
| part2 | Adapter buildDailyTrend（最近 N 天，缺省 30，天数 1–365 校验）+ Bridge 二重载槽 + 设置页同一区块内按日趋势卡片（天数 SpinBox 1–90）与卡外展示区（每日一行总量，无记录的天不补 0、不进列表）；Service 与纯领域汇总口径一行未动 | 154 |
| part3 | 纯领域 build_daily_char_ranking（只取该日日行、他日行过滤，Phase 8 同款三榜 + 分桶口径、达标字与码点断平、空日非错误）+ CharStatsService.daily_char_ranking（先 flush 再读当日日表、无日仓返回空榜）+ CLI daily-ranking 子命令（--day 缺省今天，非法返回码 2）+ Adapter buildDailyCharRanking（空串即今天）与 Bridge 二重载槽 + 设置页同一区块内今日单字榜单卡片（榜单字数 / 最低次数 SpinBox）与卡外展示区（总量 + 三榜 + 分桶 + 独立状态行）；QML 不设日期文本框（指定日走 CLI） | 155 |
| part4 | Adapter 新增 exportDailyTrend / exportDailyCharRanking 与各一对 exported / exportFailed 专用信号（导出失败不复用趋势 / 榜单 Failed 信号，以免清空已展示区）、Bridge 转发信号并提供系统保存对话框槽与直写路径槽（AcceptSave / 缺省 char-stats-daily-trend.json / char-stats-daily-ranking.json）、设置页趋势卡与榜单卡内各新增导出按钮（按面板参数导出，成功与失败只改状态行、不碰展示区）；趋势导出文件为 QML 侧完整 payload（days 列表与 CLI daily 口径逐项一致），榜单导出文件与 CLI daily-ranking --out 逐项一致 | 156 |

### 2. 链路闭环的另一端：经 Adapter 的查看 → 导出往返

收口门禁 `tests/test_phase9_closure.py` 用真实 SQLite 库、经
CharStatsAdapter 信号跑通整条界面链路，而非只断言文件存在：
趋势查看结果与同参数 `daily_totals()` 一致、导出文件与查看
payload 逐项一致（indent=2 JSON + 末尾换行）、重复生成一致
且日表与累计表均未改动、30 天窗口排除 40 天前的行；榜单
查看结果与同参数 `daily_char_ranking()` 一致（三榜顺序与分桶
逐项锁死）、导出文件与查看结果逐项一致、min_count 只过滤
榜单与分桶而不动 totals、空日查看与导出均为成功而非失败；
导出失败只发专用 exportFailed、不发查看 Failed、无服务时
四路均发失败信号而不抛异常。

### 3. 链路文件与格式不变量

- 领域：`src/backend/domain/services/char_daily_report.py`
  （`build_daily_totals` / `build_daily_char_ranking`，无 Qt、
  无 IO、不改输入行）。
- 服务：`CharStatsService.daily_totals` /
  `CharStatsService.daily_char_ranking`（先 flush 再读日表，
  日仓缺失时趋势返回空列表、榜单返回空榜结构）。
- CLI：`scripts/char_stats_sync.py` 的 `daily` /
  `daily-ranking` 子命令齐全。
- Adapter：`buildDailyTrend` / `buildDailyCharRanking` /
  `exportDailyTrend` / `exportDailyCharRanking` 四个入口齐全，
  八路信号（每路 loaded / failed / exported / exportFailed）
  齐全，无服务时均发失败信号、不抛异常。
- Bridge：八路信号转发齐全，槽齐全（趋势 / 榜单各一对
  对话框槽与直写路径槽，缺省文件名
  `char-stats-daily-trend.json` /
  `char-stats-daily-ranking.json`）。
- QML：`src/qml/settings/CharStatsSyncSection.qml` 同一区块内
  趋势卡（天数 SpinBox + 查看按钮 + 导出按钮）与榜单卡
  （榜单字数 / 最低次数 SpinBox + 查看按钮 + 导出按钮），
  卡外展示区，八路信号处理器齐全；导出失败处理器只改
  各自的状态行、不碰 Loaded 标志与展示区。
- 格式：趋势与榜单均无时间戳、同一输入同一输出；导出文件
  为 indent=2 JSON + 末尾换行，与 CLI `--out` 一致；无记录
  的天不补 0、不进趋势列表，无记录的某日榜单为空榜而非错误。

## 决策

- 宣告 Phase 9 完成：范围 = 按日字符统计的完整链路（日粒度
  记录 + 按日趋势查看 + 按日单字榜单查看 + 两路设置页导出）。
  后续按日字符统计工作按新需求立项，不再挂 Phase 9 名下。
- 新增收口门禁 `tests/test_phase9_closure.py`（9 测）：Phase 9
  四轮 ADR 存在且收口 ADR 存在、经 Adapter 的趋势查看 →
  导出往返与只读性、趋势窗口、经 Adapter 的榜单查看 → 导出
  往返、min_count 口径、空日非错误、导出失败隔离、无服务
  失败信号、领域 / 服务 / CLI / Adapter / Bridge / QML 的
  界面表面齐全、导出失败处理器不碰 Loaded 与展示区。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `test_phase9_closure.py` 9 测 + Phase 9
  相关组（part1 / part2 / part3 / part4 既有测试）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做趋势折线图：多行文本已满足复盘需求，图表仍属后续候选
  （ADR-154 / ADR-156 同款理由）。
- 不做远端传输与求和式合并：仍未立项（见 ADR-152 后续）。
- 不做 QML 指定日榜单入口：QML 只给今日榜单，指定日仍走
  CLI daily-ranking（见 ADR-155 排除决定）。
- 不做日表进快照 / 恢复碰日表：快照 / 增量 / 恢复 / 水位一律
  不动（见 ADR-153 排除决定）。
- 不改 Phase 6/7/8/9 的纯领域、服务、仓库协议与 CLI 一行；
  不改 SettingsPage 与 qmldir；不碰 fork 试算分支与 main 分支；
  不动三仓中的另外两仓（open-typing-texts / ott-source-hub）。

## 后续

- Phase 9-part5 完成；下一轮按新需求立项（趋势折线图、远端
  传输与求和式合并仍未立项，均为候选）。
- 趋势 / 榜单口径变更时，CLI、Adapter 查看与导出、QML 展示
  四路必须同口径，本轮测试即为该一致性的回归锁。
