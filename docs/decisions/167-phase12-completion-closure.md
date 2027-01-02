# ADR-167: Phase 12 完成宣告——按日明细导出区间账本收口（Phase 12-part3）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 12 自 part1（ADR-165）起，把 Phase 11 留下的缺口——
“回执只防同一文件重复导入，不防同一设备两次导出区间重叠的
不同文件”——从一句“调用方导出时应选不重叠的区间”变成机器
可执行的守卫：part1 落本机导出区间账本（后端 + CLI），
part2 把它接到设置页（Adapter + Bridge + 传输卡内守卫导出
按钮与放行按钮）。part2 之后，设置页按日链路已完整：
只读导出 / 守卫导出 + 放行 / 预览导入 + 确认后导入。
本轮不再新增组件与统计口径：实地审计 Phase 12 的既定范围
是否全部落地，把收口不变量固化为自动化门禁，并宣告
Phase 12 完成；未完成或有意不做的项如实列在“不做 / 后续”
中，不以宣告掩盖。

编号说明：Phase 12 的 ADR 是连续的——165（part1）、
166（part2），本收口为 167。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part2 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---:|
| part1 | 纯领域账本 char_daily_export_ledger（账本行 + 闭区间重叠判定，相邻不重叠）+ SQLite 新表 daily_export_ledger（主键传输指纹、同一指纹只留首次记录）+ CharStatsService 守卫入口 export_daily_detail_guarded / list_daily_export_ledger（重叠默认拒绝且不记账、显式放行不重复记账、空导出不记账、无账本仓库退化为只读导出）+ CLI daily-export --guarded [--allow-overlap] 与 daily-export-ledger（拒绝返回码 2 且不写输出文件、写盘成功后才记账） | 165 |
| part2 | Service 新增 record_daily_export（只做写盘成功后的补记账，不做重叠判定）+ Adapter 新增 exportDailyDetailGuarded 与 guardedExported / guardBlocked / guardedExportFailed 三路信号（先查账、只读导出、写盘，写盘成功后才记账；不调写盘前记账版守卫方法）+ Bridge 转发信号并提供对话框槽与直写路径槽（含 allow_overlap 三参）+ 设置页同一区块内新增守卫导出按钮与放行按钮（blocked 时状态行展示重叠区间，放行用同一路径直接放行，成功文案区分已记账 / 无账本能力 / 空区间 / 已在账本中） | 166 |

### 2. 三路同账本同口径：Service / Adapter / CLI 守卫闭环

收口门禁 `tests/test_phase12_closure.py` 用真实 SQLite 库、
固定日期行（2026-10-01 的 10 次、2026-10-02 是 3 次、
2026-10-03 我 5 次）跑通同一守卫闭环，而非只断言文件存在：
Service 路首导 10-01 至 10-02 记账（账本 1 行、行数 2），
10-02 单日重叠导出被拒（exported 为 False、payload 为 None、
账本仍 1 行），同区间显式放行成功且不重复记账（recorded 为
False、账本仍 1 行），相邻的 10-03 单日导出新增第 2 行，
空区间导出放行且不记账（账本仍 2 行）。Adapter 路用当日种子
（的 10 次 1 错、我 5 次 0 错）走通首导记账 → 同窗口重叠
blocked 且零写盘零记账 → 同一路径放行成功且不重复记账；
另用全新库验证写盘失败隔离：写盘失败发 failed 且账本仍空，
随后一次合法导出照常记账，不受失败阻挡。CLI 路用同一固定日期库走通
--guarded 首导（返回码 0、载体 2 行、账本 1 行）→ 重叠拒绝
（返回码 2、不写输出文件、账本仍 1 行）→ --allow-overlap
放行（返回码 0、账本仍 1 行）→ 空区间 --guarded 放行且
不记账（账本仍 1 行）；daily-export-ledger 每次只读打印，
本身不改账本行数。

### 3. 界面表面与失败隔离不变量

- Adapter 守卫方法与三路信号、Bridge 三路信号转发与两个槽
  （对话框槽与含 allow_overlap 三参的直写路径槽）齐全；
  设置页守卫导出按钮与放行按钮齐全（放行按钮仅 blocked 时
  可见，用 blocked 时记下的同一路径与天数直接放行，不再弹
  一次对话框）；SettingsPage 与 qmldir 零改动。
- blocked 不是失败：blocked 处理器只记待放行路径与天数、
  展示重叠区间，不清空导入预览状态；blocked 后同一路径放行
  是唯一继续路径，成功或失败后清掉待放行路径，避免旧路径
  被误放行。
- 守卫失败隔离：写盘失败与参数非法发专用
  guardedExportFailed 信号，不发 exported / blocked，不记账，
  不碰导入预览状态与确认对话框；失败后账本行数不变，随后
  一次合法导出不受它阻挡。
- 两段提交锁死点：Adapter 源码不含写盘前记账版 Service 方法
  名——记账只走写盘成功后的 record_daily_export；CLI 同款：
  写盘成功后才记账，写盘失败不记账。
- 空导出非错误：空区间守卫导出照常写盘、发 exported，
  只是不记账；空账本的守卫导出仍产出载体（退化语义见
  ADR-165），调用方不得把“无账本”读成“无重叠导出”。

## 决策

- 宣告 Phase 12 完成：按日明细导出区间账本（纯领域重叠判定 +
  账本表 + Service 守卫入口 + CLI 守卫与账本只读打印）与
  设置页守卫导出入口（Adapter + Bridge + 守卫导出按钮与
  放行按钮）全部落地且收口门禁通过。
- 本轮不改纯领域 / Service / Adapter / Bridge / CLI 一行，
  不改 SettingsPage，不改传输卡片与守卫导出按钮本身；
  只新增收口门禁测试、收口 ADR 与 ARCHITECTURE.md 同步。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase12_closure.py`
  （三轮 ADR 存在、Service 守卫闭环、Adapter 守卫闭环与
  写盘失败隔离、CLI 守卫闭环与账本只读、QML 守卫按钮与
  处理器与待放行路径清理静态契约、SettingsPage 与
  qmldir 零改动）。
- ruff check 本轮文件通过（项目 .venv 内 pin 的 ruff，
  权威校验以项目 .venv 为准，见 ADR-162），ruff format
  本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）
  与基线逐项比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做多设备水位同步：本账本只存于导出方本地库，没有设备
  维度、不跨库传播、不参与导入侧判定；ADR-131 的原话至今
  有效，不得把账本说成水位同步。真正的设备维度增量口径
  仍属后续立项，立项时须先定设备维度的增量口径。
- 不做导入侧区间重叠检测：导入方只认回执与整包校验，见
  ADR-165；守卫的责任在导出侧，导入侧不替导出方背
  “区间选错了”的锅。
- 不做账本列表页：设置页只给 blocked 一个重叠提示，不展开
  完整账本清单；查账本仍走 CLI daily-export-ledger。
- 不改载体格式、指纹算法、加法合并语义与回执表；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。

## 后续

- Phase 12 完成；设置页按日链路至此完整（趋势查看 →
  趋势图 → 榜单查看 → 榜单图 → 两路导出 → 按日明细传输 →
  守卫导出 + 放行）。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把账本说成
  水位同步。
