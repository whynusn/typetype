# ADR-164: Phase 11 完成宣告——按日明细离线传输收口（Phase 11-part3）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 11 自 part1（ADR-162）起，把 Phase 9 的按日数据从
“只能本机看”做成“可以离线搬运”：part1 落按日明细载体
（领域校验 + 指纹回执 + Service 三路入口 + CLI
daily-export / daily-import），part2 把它接到设置页
（Adapter 三路方法与五路信号 + Bridge 对话框槽与直写
路径槽 + 按日明细传输卡片与确认对话框）。part2 之后，
设置页按日链路已完整：导出 → 预览 → 确认后导入，
与快照同步入口并列。本轮不再新增组件与统计口径：
实地审计 Phase 11 的既定范围是否全部落地，把收口
不变量固化为自动化门禁，并宣告 Phase 11 完成；
未完成或有意不做的项如实列在“不做 / 后续”中，
不以宣告掩盖。

编号说明：Phase 11 的 ADR 是连续的——162（part1）、
163（part2），本收口为 164。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part2 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---:|
| part1 | 纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义，与累计快照 max 语义不同 | 162 |
| part2 | Adapter 新增 exportDailyDetail / previewDailyDetailImport / importDailyDetail 与五路信号（导出失败专用信号，不清空导入预览状态；预览与导入失败共用信号）+ Bridge 转发信号并提供对话框槽与直写路径槽（缺省 char-stats-daily-detail.json）+ 设置页同一区块内新增按日明细传输卡片（天数 SpinBox 1–365、缺省 30）与确认对话框（预览报告 + 加法不可撤销明示、不设备份，已导入文件不弹对话框） | 163 |

### 2. 两路同载体同口径：Adapter 链路与 CLI 链路互通

收口门禁 `tests/test_phase11_closure.py` 用真实 SQLite 库、
经 CharStatsAdapter 信号跑通整条界面链路，并用 CLI 走通
同一载体的第二条路，而非只断言文件存在：源库种子
（今天：的 10 次 1 错、我 5 次 0 错）经 Adapter 导出，
文件内容与同参数 `export_daily_detail()` 逐项一致，
且条目带原始 `totalMs` 字段（不用只给 avgMs 的
`to_dict()`，否则往返求和失真）；目标库预置的 2 次
与源库的 10 次加法合并为 12 次、总耗时为两行之和，
不是快照的 max 语义；导入后当日总量为 17 次；
重复导入时预览与导入均报 already_imported、
applied_rows 为 0、库严格不变。CLI 路用固定日期
行（2026-10-01 的 10 次、2026-10-02 是 3 次）走通
导出 → 干跑（不写盘、目标 daily 为空）→ 导入
→ 重复导入 no-op，干跑后目标库仍为空、导入后
两日总量分别为 10 与 3，与 Adapter 链路同一载体。

### 3. 界面表面与失败隔离不变量

- Adapter 三路方法与五路信号、Bridge 五路信号转发与
  五个槽（对话框槽与直写路径槽）齐全；设置页卡片
  （天数 SpinBox、导出按钮、预览按钮）与确认对话框
  （预览报告 + 前 20 行 changed_rows + 加法不可撤销
  明示 + 不设备份）齐全；SettingsPage 与 qmldir 零改动。
- 已导入文件不弹对话框：预览处理器里
  already_imported 分支在 `dailyDetailConfirmDialog.open()`
  之前 return，收口测试按处理器源码顺序锁死这一条。
- 导出失败隔离：导出失败只发专用 ExportFailed 信号，
  不发 previewed / imported，不碰导入预览状态与确认
  对话框（导出失败处理器源码不含 pendingDailyDetail
  与对话框引用）；导出失败后同一文件仍可正常导入。
- 空区间非错误：无记录区间导出空载体、发 exported，
  不是失败；非法文件预览与导入各发一次 failed，
  且库严格不变（零写盘）。
- changed 口径不混用：预览报告的 changed 只计已存在
  行确实变化的行，changed_rows 则列出全部将变化的
  行（含新增行），与 ADR-162 的口径一致，收口测试
  以“的已存在变、我新增”一例同时锁死两者
  （changed 为 1、changed_rows 为两行）。

## 决策

- 宣告 Phase 11 完成：按日明细离线传输（领域载体 +
  回执防重 + Service + CLI）与设置页入口（Adapter +
  Bridge + 传输卡片 + 确认对话框）全部落地且收口门禁通过。
- 本轮不改纯领域 / Service / Adapter / Bridge / CLI 一行，
  不改 SettingsPage，不改传输卡片与确认对话框本身；
  只新增收口门禁测试、收口 ADR 与 ARCHITECTURE.md 同步。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase11_closure.py`
  （三轮 ADR 存在、Adapter 导出 → 预览 → 导入加法合并
  与重复导入 no-op、空区间空载体、导出失败隔离、
  非法文件零写盘、CLI 导出 → 干跑 → 导入 → 重复导入
  同载体往返、QML 卡片与对话框与失败隔离静态契约、
  SettingsPage 与 qmldir 零改动）。
- ruff check 本轮文件通过（项目 .venv 内 pin 的 ruff，
  权威校验以项目 .venv 为准，见 ADR-162），ruff format
  本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）
  与基线逐项比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做多设备水位同步：回执只防“同一文件重复导入”，
  不防“同一设备两次导出区间重叠的不同文件”（指纹不同，
  是不同传输）——调用方导出时应选不重叠的区间；
  真正的设备维度增量同步仍属后续立项，ADR-131 的原话
  至今有效，不得把回执说成水位同步。
- 不做加法导入的回滚与备份：见 ADR-162 / ADR-163，
  备份的日明细同样只能加法导入，起不到回滚作用，
  设了反而误导；导入前核对的唯一安全网就是预览报告本身。
- 不改日行字段或榜单口径；载体校验、指纹、加法合并、
  预览与 CLI 四路仍以 part1 测试为一致性回归锁。
- 不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 11 完成；设置页按日链路至此完整（趋势查看 →
  趋势图 → 榜单查看 → 榜单图 → 两路导出 → 按日明细传输）。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度
  的增量口径（ADR-131 的原话至今有效），不得把回执说成
  水位同步。
