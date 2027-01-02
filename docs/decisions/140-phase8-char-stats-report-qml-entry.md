# ADR-140: Phase 8-part2——字符统计学习分析报告 QML 入口

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 8-part1（ADR-139）把字符统计读成了一份本地学习报告：
纯领域聚合 + Service + CLI report 子命令，但界面上仍看不到它——
用户想看“我总体练了多少、哪几个字最弱、最慢”时，仍须切到
终端跑 CLI。Phase 7-part1 / part3（ADR-135 / ADR-137）已确立
字符统计 QML 入口的接线范式：Adapter 方法 + 信号、Bridge 转发
信号 + 槽、settings 区块卡片 + 状态行、SettingsPage 只做实例化。
本轮把同一范式套到报告上，补上 ADR-139 明确留下的 part2 候选，
不改报告口径、不改快照语义、不碰 main 分支、不动另外两仓，
不碰 fork 试算分支（其合并另由用户确认，本轮开始时它已并入
dev/overhaul，与本轮改动无文件冲突）。

## 决策

- `CharStatsAdapter` 新增 `buildReport(top_n=10, min_count=5)` 与
  两路信号 `charStatsReportLoaded(dict)` / `charStatsReportFailed(str)`：
  直通 `CharStatsService.build_report()`（先 flush 再读库全集，
  只读聚合）；无服务或参数非法（ValueError / TypeError）时发
  failed 信号、不抛异常（QML 路径无 try 接应），与快照入口的
  “无服务发 failed”约定一致。参数缺省与 CLI report 子命令一致。
- `Bridge` 转发两路信号，并提供三重载槽
  `buildCharStatsReport()` / `(int)` / `(int, int)`，直通 Adapter；
  不设文件对话框——报告导出 JSON 仍只走 CLI report `--out`，
  界面只做展示，不新增写盘面。
- `settings/CharStatsSyncSection.qml`（沿用 Phase 7-part3 在同一
  区块内加卡片的做法，不新增区块文件、不改 qmldir、不改
  SettingsPage 区块数）新增“学习分析报告”卡片：按钮
  `查看学习报告` 调 `appBridge.buildCharStatsReport()`（缺省参数）；
  展示区放卡片外（SettingCard 内容槽为横向右区，放不下多行榜单，
  与底部同步状态行同款全宽文本行）：总量行 + 最弱 / 最慢 /
  练得最多三行 + 错误率分桶行 + 报告状态行；`reportLoaded`
  为假时展示区隐藏、只显示“尚未生成”状态行。榜单格式化为
  “字 错误率%（n次）/ 字 平均耗时ms（n次）/ 字 n次”，空榜显示
  “暂无达标字（需至少 5 次才进榜）”，与领域层 min_count 口径一致。
- 报告只读：生成不写盘、不改库、不改快照合并语义与增量水位；
  未 flush 的会话击键经 Service.build_report() 先 flush 再读库，
  故界面报告含当前会话（与导出快照同款理由）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase8_char_stats_report_qml_entry.py`
  （Adapter 真实 SQLite 库：报告口径与 CLI 一致、榜单排序与分桶、
  未达标字不进榜、重复生成结果一致且库未改动、无服务与非法参数
  发 failed 且无 loaded；Bridge / Adapter / QML 静态契约；ADR-140 存在）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）与基线逐项比对，新增失败为 0
  （见提交信息）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做报告导出对话框：QML 路径不写盘，导出 JSON 仍只走 CLI
  report `--out`；界面一旦给导出入口，就须处理路径选择、写失败
  与水位无关的另一套失败面，本轮不引入。
- 不做报告参数面板：QML 按钮恒用缺省 top_n=10 / min_count=5；
  改参数仍走 CLI `--top-n / --min-count`；参数面板属后续候选，
  不得顺手塞进本轮。
- 不做按日 / 按会话趋势：库行只有累计值，趋势需先立项日粒度
  记录（见 ADR-139 排除决定），不得用累计值反推。
- 不做远端传输与求和式合并：仍未立项（见 ADR-138）。
- 不改 Phase 6/7 的纯领域、服务、仓库协议与 CLI 一行；不改
  SettingsPage 与 qmldir；不碰 main 分支与另外两仓。

## 后续

- Phase 8-part2 完成；候选 part3：报告参数面板、报告导出对话框、
  按日趋势（需先有日粒度记录）、远端传输与求和式合并（仍未立项，
  需单独决策）。
