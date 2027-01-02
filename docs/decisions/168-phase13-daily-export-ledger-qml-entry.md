# ADR-168: Phase 13-part1——导出区间账本列表设置页入口

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 12 在 ADR-167 收口时如实留下了一项“有意不做”：
设置页只给 blocked 一个重叠提示，不展开完整账本清单；
查账本仍走 CLI daily-export-ledger。账本本身（ADR-165）
与守卫导出入口（ADR-166）都已落地，缺的只是“在设置页
看到账本”这一只读入口：用户想核对“我到底记账了哪些
区间”时，不必切出应用跑 CLI。本轮只补这一入口，不新增
统计口径、不改账本格式、不改守卫判定。

编号说明：Phase 13 自本轮起，ADR-168 为 part1。

## 决策

- Adapter 新增 `loadDailyExportLedger` 与
  `charStatsDailyExportLedgerLoaded` /
  `charStatsDailyExportLedgerFailed` 两路信号，直通
  `CharStatsService.list_daily_export_ledger`：不 flush、
  不写库、不记账。无服务或账本行损坏（缺字段 / 类型非法）
  发 failed，不发含糊的 loaded；账本不支持的仓库仍发
  loaded 但 `ledger_supported` 为 False、`entries` 为空。
- Bridge 转发两路信号并提供
  `loadCharStatsDailyExportLedger` 槽（无对话框、无写盘，
  QML 点按钮即调本槽）。
- 设置页在按日明细传输卡后新增“导出区间账本”卡片
  （查看按钮 + 账本行文本展示 + 状态行）：每行展示
  “声明区间（共 N 行，导出于时间，指纹前 12 位…）”，
  指纹截断只做展示，完整指纹仍走 CLI daily-export-ledger。
  无账本能力时状态行明示“本机无账本能力”，不得把空列表
  读成“无重叠导出”；失败时清空旧列表，避免旧账本残留。
- SettingsPage 与 qmldir 零改动（沿用 Phase 11-part2 在
  同一区块内加卡片的做法）；纯领域 / Service / CLI 一行未动；
  只读导出与守卫导出一行未动。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase13_daily_export_ledger_qml.py`
  （无服务失败、空账本 supported 且空、记账的守卫导出进
  列表且查看本身只读不新增行、损坏账本行失败且无 loaded、
  Adapter / Bridge 表面、卡片与处理器与指纹截断静态契约、
  SettingsPage 与 qmldir 零改动、ADR 存在性）。
- ruff check 本轮文件通过（项目 .venv 内 pin 的 ruff，
  权威校验以项目 .venv 为准，见 ADR-162），ruff format
  本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）
  与基线逐项比对：失败 / 错误节点 29 项，基线 34 项；
  唯一类别变化的节点是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为 13 个 app 场景
  全部装配失败 `InvalidURL: Invalid port: ':1]'`，与本轮 QML
  改动无关——在干净树（stash 本轮全部改动后）重跑同一测试
  同样失败，故属既有环境性失败，不计为本轮新增失败；
  其余失败节点均为基线已有项（update_checker 的 httpx
  InvalidURL 系列与 ui_probe 沙箱系列），本轮目标测试 8 项
  全过（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做账本行删除 / 编辑：账本是守卫判定的事实记录，
  删行会让已导出的区间重新可导，等于绕过守卫；要清账本
  只能换库，不在本卡片给删除入口。
- 不做多设备水位同步：账本不是多设备水位同步，本账本只存于导出方本地库，没有设备
  维度、不跨库传播、不参与导入侧判定；ADR-131 的原话至今
  有效，不得把账本说成水位同步。真正的设备维度增量口径
  仍属后续立项，立项时须先定设备维度的增量口径。
- 不做导入侧区间重叠检测：导入方只认回执与整包校验，
  见 ADR-165；守卫的责任在导出侧。
- 不改载体格式、指纹算法、加法合并语义与回执表；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。

## 后续

- Phase 13-part1 完成；设置页按日链路新增只读账本查看
  （趋势查看 → 趋势图 → 榜单查看 → 榜单图 → 两路导出 →
  按日明细传输 → 守卫导出 + 放行 → 账本列表查看）。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把账本说成
  水位同步。
