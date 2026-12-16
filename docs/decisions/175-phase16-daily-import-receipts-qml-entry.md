# ADR-175: Phase 16-part1——按日明细导入回执设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 11（ADR-162）在本机库里建了按日明细导入回执表
`daily_import_receipts`：每次真实导入在同一事务内记一行
（传输指纹 / 导入时间 / 行数），重复导入整包 no-op 就靠它
判定。但回执此后一直只有“判定”没有“查看”：用户想核对
“这台机器到底导入过哪些文件、哪次导入被 no-op 挡住”时，
没有任何界面入口，只能直接查库——与 Phase 13 之前账本卡
缺失时的处境同款（见 ADR-168）。本轮只补查看入口，不新增
统计口径、不改回执格式、不改导入判定、不改载体格式与指纹算法。

## 决策

- SQLite 仓库新增 `list_daily_import_receipts()`：按
  imported_at、fingerprint 排序返回全部回执行，行字段
  fingerprint / imported_at / row_count；只读，不写库、不记账。
- Service 新增 `list_daily_import_receipts()`：直通仓库方法，
  口径为 `{"receipt_supported": bool, "entries": [...]}`，与账本
  `list_daily_export_ledger` 同款退化语义——日仓缺失或仓库无
  回执能力时 receipt_supported 为 False、entries 为空，调用方
  不得把“无回执”读成“未导入过”；只读，不 flush、不写库。
- Adapter 新增 `loadDailyImportReceipts` 与
  `charStatsDailyImportReceiptsLoaded` /
  `charStatsDailyImportReceiptsFailed` 两路信号：行校验
  （fingerprint / imported_at 为 str、row_count 可 int 化）不过
  发 failed，不发含糊的 loaded；无服务发 failed；不支持的仓库
  仍发 loaded（receipt_supported 为 False）。
- Bridge 转发两路信号并提供 `loadCharStatsDailyImportReceipts`
  槽（无对话框、无写盘）。
- 设置页在账本卡后新增“导入回执”卡：查看按钮 + 回执行文本
  展示 + 状态行，指纹缺省只展示前 12 位加省略号（与账本卡
  同款）；Loaded 处理器区分不支持（明示“无回执能力”，不等于
  “未导入过”）与空表（“暂无导入回执”）；Failed 处理器清空旧
  列表，避免旧回执残留。SettingsPage 与 qmldir 零改动。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做回执行删除 / 编辑：回执是幂等判定的事实记录，删行会让
  已导入文件重新可导、重复加法 double-count，见 ADR-162。
- 不做回执导出：本轮只补查看；账本导出（ADR-173）是另一张卡，
  回执导出若立项须另起 ADR，不得顺手塞进本轮。
- 不做导入侧区间重叠检测：回执只防同一文件重复导入，不防
  区间重叠的不同文件（指纹不同），见 ADR-162 的边界说明；
  查看不改变该语义，不得把回执说成区间守卫。
- 不做多设备水位同步：回执仍是导入方本地记录，不是多设备水位同步，
  没有设备维度、不跨库传播；ADR-131 的原话至今有效。
- 不改载体格式、指纹算法、加法合并语义与账本；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 tests/test_phase16_part1_daily_import_receipts.py
  全过（无服务失败、空回执 supported 且空、真实导入进回执且
  查看只读、重复导入 no-op 且回执仍恰 1 行、损坏回执行失败且
  无 loaded、不支持仓库诚实空视图、Adapter / Bridge 表面、
  卡片与处理器与失败清空静态契约、SettingsPage 与 qmldir
  零改动、ADR 存在性）。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对：2319 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，新增失败为 0；29 项全部是基线已有项
  （update_checker 的 httpx InvalidURL 系列、builtin /
  container / ott_rule_interpreter 组与 ui_probe 沙箱 / 真机
  系列），基线另有 5 项现已通过（ui_probe 隔离 / 冒烟 / 场景
  自检类）；唯一类别变化的节点是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为既有环境性
  `httpx.InvalidURL` 系列，与本轮改动无关（Phase 14-part1 已在
  干净树上证实同款失败）。

## 后续

- Phase 16-part1 完成；设置页按日链路至此在导出侧（账本查看）
  与导入侧（回执查看）各有一张只读审计卡。
- 回执导出、完整指纹切换若立项，须另起 ADR，不得默认已包含。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度的
  增量口径（ADR-131 的原话至今有效），不得把回执说成水位同步。
