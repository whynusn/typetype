# ADR-166: Phase 12-part2——按日明细守卫导出设置页入口（两段提交，不碰只读导出）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 12-part1（ADR-165）把区间账本做成了后端 + CLI：CLI
`daily-export --guarded` 先查账、写盘成功后才记账，拒绝时返回码
2 且不写输出文件。但设置页仍无守卫入口：用户在卡片里点“导出
按日明细”走的是只读导出（ADR-165 锁死的一行未动），同一区间
反复导出、拿到另一台设备导入仍会 double-count——part1 留下的
缺口在界面侧依然敞着。

缺口实测：part1 的 Service 三路入口（list_daily_export_ledger /
export_daily_detail_guarded）与 CLI 均已目标测试覆盖，但 Adapter /
Bridge / CharStatsSyncSection 三层均无守卫入口；若 QML 直接复用
只读导出按钮，守卫语义永远到不了用户手里。

## 决策

- Service 新增 `record_daily_export(start_day, end_day)`：只做
  “写盘成功后的补记账”一件事，不做重叠判定——空区间不记账、
  日仓缺失或仓库无记账能力时 recorded 为 False、ledger_supported
  为 False、日期非法时 ValueError。它是 Adapter 两段提交的
  第二段，不是查账的替代。
- Adapter 新增 `exportDailyDetailGuarded(path, days, allow_overlap)`
  与三路信号：guardedExported / guardBlocked / guardedExportFailed。
  顺序与 CLI --guarded 同款两段提交，先查账、只读导出、写盘，
  写盘成功后才记账；重叠且未放行时发 blocked 信号、不写文件、
  不记账；空导出与无账本仓库恒不记账；参数非法、账本损坏或
  写盘失败发 guardedExportFailed、不抛异常、不记账。
- 本轮锁死一个“不调用”：Adapter 不调 Service 的写盘前记账版
  守卫方法——它在写盘前就记账，QML 写盘失败会留下一条挡住
  日后导出的账本行，与 ADR-165“写盘失败不记账”直接冲突。
  重叠判定复用纯函数 find_overlapping_ranges，记账走新增的
  record_daily_export，口径与 CLI 逐项一致，不另起口径。
- 信号隔离与既往入口同款：blocked 是专用信号，不是失败——
  拒绝不复用 exportFailed，以免被读成“导出失败”；guarded
  失败走专用 guardedExportFailed，不碰导入预览状态与已展示区。
- Bridge 转发三路信号并提供对话框槽与直写路径槽：
  exportCharStatsDailyDetailGuarded（保存对话框，缺省
  char-stats-daily-detail.json）/ exportCharStatsDailyDetailGuardedTo
  （含 allow_overlap 三参，供测试与放行按钮程序化调用）。
- 设置页同一区块内新增守卫导出按钮与放行按钮（SettingsPage
  与 qmldir 零改动，沿用 Phase 11-part2 在同一区块内加卡片的
  做法）：守卫导出按钮走保存对话框；blocked 时状态行展示
  重叠区间（起止日 + 行数），“仍要导出（放行重叠）”按钮才
  可见，用 blocked 时记下的同一路径与天数直接放行，不再弹
  一次对话框；成功或失败后清掉待放行路径，避免旧路径被误放行。
  成功文案区分四态：已记账 / 无账本能力未记账 / 空区间未记账 /
  已在账本中不重复记账（放行重导出同一指纹只留首次记录）。

## 记账规则（本轮锁死，调用方不得另行解释）

- 写盘失败不记账：记账只发生在写盘成功之后，写盘前任何
  失败（参数非法、账本损坏、写盘 OSError）都不留账本行。
- 拒绝不写盘、不记账：blocked 的导出在文件系统与账本上均
  无痕迹，随后一次合法导出不受它阻挡。
- 空导出永不记账：与 ADR-165 同款理由，空载体不含传输。
- 同一指纹只留首次记录：放行重导出不新增行，成功文案据此
  区分“已记账”与“已在账本中”。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做多设备水位同步：本账本不是多设备水位同步——它没有
  设备维度、不跨库传播、不参与导入侧判定；真正的设备维度
  增量口径仍属后续立项，不得把账本说成水位同步。
- 不做导入侧区间重叠检测：导入方只认回执与整包校验，见
  ADR-165；守卫的责任在导出侧。
- 不改只读导出：exportDailyDetail 与不带守卫的卡片按钮一行
  未动；守卫是新增的可选路径，不是默认行为变更。
- 不改载体格式、指纹算法、加法合并语义与回执表；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。
- 不做账本列表页：本轮只给 blocked 一个重叠提示，不在设置页
  展开完整账本清单；查账本仍走 CLI daily-export-ledger。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase12_daily_detail_guarded_qml.py` 全过：
  Adapter 守卫导出（首导记账、重叠拒绝且不写文件不记账、
  放行成功且不重复记账、空导出写盘不记账且不挡后导、写盘
  失败不记账且后导不受阻、无服务与非法天数失败且零写盘零
  记账、无账本仓库退化为普通导出）、Service.record_daily_export
  （空区间不记账、显式调用才记账、同一指纹不新增行、相邻
  区间新增行）、Bridge / Adapter / QML 静态契约（信号、槽、
  接线、守卫按钮与放行按钮、三路处理函数、SettingsPage 与
  qmldir 零改动、守卫路径不复用写盘前记账方法）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试与 `fail_after.txt` 基线按测试 ID 逐项比对，新增失败为 0
  （见提交信息）。提交只留本地，未 push，main 未动。

## 后续

- Phase 12-part2 完成；设置页按日明细入口至此完整（只读导出 /
  守卫导出 + 放行 / 预览导入 + 确认后导入），与快照同步入口并列。
- Phase 12 完成宣告与收口门禁属后续候选；多设备水位同步仍属
  后续立项，立项时须先定设备维度的增量口径。
