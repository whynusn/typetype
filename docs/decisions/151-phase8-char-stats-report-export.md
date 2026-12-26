# ADR-151: Phase 8-part4——字符统计学习分析报告 QML 导出

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 8-part2（ADR-140）把报告接到设置页，但只展示、不写盘；
ADR-150 明确把“导出对话框”列为后续候选，报告存档仍只走 CLI
`report --out`。本轮把它落为设置页同一报告卡内的“导出报告 JSON”
按钮，不改报告口径、不改快照语义、不碰 main 分支、不动另外两仓。

## 决策

- `CharStatsAdapter.exportReport(path, top_n=10, min_count=5)`：
  先经 `CharStatsService.build_report()` 算出完整报告再写盘，写盘
  格式与 CLI 一致（indent=2 的 JSON + 末尾换行）；参数非法、
  写盘失败或无服务时发失败信号、不抛异常；成功发
  `charStatsReportExported`（path / top_n / min_count / totals 摘要，
  完整报告在文件里，不经信号再发一份）。导出不改库、不推进
  快照水位——导出本身不产生同步语义，同一报告可反复导出。
- 导出失败用专用信号 `charStatsReportExportFailed`，不复用
  `charStatsReportFailed`：后者的 QML 处理器会置 `reportLoaded`
  为假并写“报告生成失败”。导出失败不应清空已展示的报告，
  也不应把“导出失败”说成“生成失败”；两路信号在 Bridge 各自
  转发，QML 各自接线。
- Bridge 提供对话框槽与直写路径槽（与快照导出同款分工）：
  `exportCharStatsReport(top_n, min_count)` 开系统保存对话框
  （AcceptSave / 缺省后缀 json / 过滤“报告 JSON (*.json)”/
  缺省文件名 `char-stats-report.json`，用户取消时不调用 Adapter、
  不发信号）；`exportCharStatsReportTo(path, top_n, min_count)`
  供测试与程序化调用。参数取调用方传入的面板值，与本次查看
  用的参数同一口径。
- `settings/CharStatsSyncSection.qml` 同一报告卡内新增导出按钮，
  不新增区块文件、不改 qmldir、不改 SettingsPage 区块数：
  按钮按面板 SpinBox 值调对话框槽；导出成功只改状态行
  （“报告已导出：路径（榜单 N 条，最低 M 次）”），不改动
  已展示的榜单；导出失败只改状态行，不清展示区。查看本身
  仍不写盘，只有点导出才写所选路径那一份文件。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase8_char_stats_report_export.py`
  （Adapter 导出文件与同参数 build_report 口径一致、top_n /
  min_count 透传、参数非法与写盘失败发 exportFailed 且不产生
  文件、无服务发 exportFailed、导出失败不走 reportFailed；
  Bridge 静态契约：两路新信号与转发、对话框槽与直写槽、
  对话框样式、相邻槽装饰器未被抢占；QML 静态契约：导出按钮
  参数化调用、两路导出处理器、导出失败不碰 reportLoaded、
  ADR-151 存在）。
- part2 / part3 的报告测试随合同变更同步检查：生成失败处理器
  仍是唯一清展示区的那一个，导出路径不干扰查看路径。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）与基线逐项比对，新增失败为 0
  （见提交信息）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做按日 / 按会话趋势：库行只有累计值，趋势需先立项日粒度
  记录（见 ADR-139 排除决定），不得用累计值反推。
- 不做远端传输与求和式合并：仍未立项（见 ADR-138）。
- 不做导出后自动打开文件或自动导入：导出只是写一份 JSON，
  导入仍走快照导入卡，报告 JSON 不是快照格式、不可导入。
- 不改 Phase 6/7/8 的纯领域、服务、仓库协议与 CLI 一行；不改
  SettingsPage 与 qmldir；不碰 fork 试算分支与 main 分支。

## 后续

- Phase 8-part4 完成；候选 part5：Phase 8 完成宣告与收口门禁
  （实地审计 part1–part4 闭环后宣告，与 Phase 5/6/7 收口同款），
  或按日趋势（需先有日粒度记录，单独立项）。
