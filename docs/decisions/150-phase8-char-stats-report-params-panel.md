# ADR-150: Phase 8-part3——字符统计学习分析报告参数面板

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 8-part2（ADR-140）把报告接到设置页，但按钮恒用缺省参数
（top_n=10 / min_count=5）；改参数仍须走 CLI `--top-n / --min-count`。
ADR-140 明确把参数面板列为后续候选。本轮把它落为设置页内的一组
控件，不改报告口径、不改快照语义、不碰 main 分支、不动另外两仓。

## 决策

- `settings/CharStatsSyncSection.qml` 同一区块、同一报告卡内新增
  参数行（不新增区块文件、不改 qmldir、不改 SettingsPage 区块数）：
  榜单字数 `reportTopNSpinBox`（from 1 / to 50 / 缺省 10）与最低次数
  `reportMinCountSpinBox`（from 1 / to 100 / 缺省 5），SpinBox 口径与
  NetworkSection / ScoreTextSection 同款（RinUI SpinBox）。
- “查看学习报告”按钮改调已有的双参槽
  `appBridge.buildCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value)`：
  Bridge 三重载槽与 Adapter `buildReport(top_n, min_count)` 在 part2
  已就位，本轮后端一行未动；缺省值与 CLI / Bridge 缺省一致，
  缺省状态下行为与 part2 完全相同。
- 参数只改本次生成：SpinBox 改值本身不自动重生成，点按钮才生成
  （与同步区块“按钮触发、状态行反馈”的范式一致，避免每拨一次
  就刷一次报告）；非法值进不了面板（SpinBox 范围已卡死），
  Adapter 的非法参数发 failed 兜底仍在。
- 空榜文案跟随本次参数：新增 `reportMinCountShown`（缺省 5），
  `onCharStatsReportLoaded` 先按面板值更新它再格式化榜单，
  空榜文案由硬编码“需至少 5 次”改为“需至少 %1 次”；
  此前硬编码在 min_count 改为 11 时会说谎，本轮一并修正。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase8_char_stats_report_params_panel.py`
  （Adapter 参数透传：top_n 截断各榜、min_count 过滤且 totals 不变、
  min_count 高于全库时榜单与分桶全空、缺省参数与 part2 一致；
  QML 静态契约：两 SpinBox id / 范围 / 缺省值、按钮参数化调用、
  空榜文案用本次 min_count、Bridge 双参槽未变、ADR-150 存在）。
- part2 的 QML 契约测试随合同变更同步更新：按钮断言由无参调用
  改为参数化调用，其余断言不变。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）与基线逐项比对，新增失败为 0
  （见提交信息）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做报告导出对话框：QML 路径仍不写盘，导出 JSON 仍只走 CLI
  report `--out`；导出入口的路径选择与写失败面属后续候选。
- 不做按日 / 按会话趋势：库行只有累计值，趋势需先立项日粒度
  记录（见 ADR-139 排除决定），不得用累计值反推。
- 不做远端传输与求和式合并：仍未立项（见 ADR-138）。
- 不改 Phase 6/7/8 的纯领域、服务、仓库协议与 CLI 一行；不改
  SettingsPage 与 qmldir；不碰 fork 试算分支与 main 分支。

## 后续

- Phase 8-part3 完成；候选 part4：报告导出对话框、按日趋势
  （需先有日粒度记录）、远端传输与求和式合并（仍未立项，
  需单独决策）。
