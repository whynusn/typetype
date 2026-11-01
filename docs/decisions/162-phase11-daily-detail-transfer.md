# ADR-162: Phase 11-part1——按日明细离线传输（导出 + 求和式导入 + 重复文件回执）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 10 收口（ADR-161）后，“远端传输与求和式合并”仍是下一阶段
候选。本轮立项 Phase 11-part1，把它落为离线载体的一步，不碰
网络、不碰服务器（typetype-server 已随 ADR-013 全部移除，传输
通道仍由用户自选文件拷贝 / 网盘 / U 盘）。

缺口实测：既有 CLI daily / daily-ranking 只导出聚合结果（每日
总量、某日榜单），丢了单字明细——另一台设备拿到聚合文件后无法
还原单字榜单；既有累计快照是 max 合并、幂等，但它不含日表，
日粒度数据此前根本没有离线载体。ADR-131 当时已写明：真正的
求和需要带设备维度的增量同步，留待后续立项，本轮不谎称已实现
多设备水位同步。

## 决策

- 新增纯领域模块 `domain/services/char_daily_transfer.py`：载体
  kind="daily-detail"、schema_version=1，顶层含 exported_at /
  start_day / end_day 与按 (day, ch) 排序的平铺 entries；条目用
  原始日行字段（totalMs 等），不用 DailyCharStat.to_dict()——
  后者只给 avgMs（四舍五入），丢 totalMs 后无法再求和往返失真，
  与 ADR-131 快照不用 to_dict() 同款理由。
- 校验整包严格、非法零写盘：kind / 版本不符、区间非法或
  start > end、条目缺失必填键 / 类型错误（含布尔冒充整数）/
  负数 / 错误数超总数 / 重复 (day, ch) / min > max（两者均 > 0
  时）/ 条目落在声明区间外，一律 ValueError；未知键忽略（前向
  兼容，见 ADR-131）。空区间产出 entries 为空的合法载体（与空
  日非错误的 Phase 9 口径一致）。
- 合并用 DailyCharStat.add() 的加法语义（计数与 total_ms 相加、
  min 忽略 0 取最小、max 取最大），与日表 add_daily_batch 的
  SQL 语义逐字一致；与累计快照的 max 语义不同，调用方不得混用。
  预览与真实导入共用同一 merge_daily_rows，故预览报告与真实
  导入一致；changed 只计已存在行合并后字段确实变化的行（与
  累计 merge_stats 同款口径），新增行另计 new，changed_rows
  则列出全部将变化的行（含新增，与累计 preview_import 的
  changed_chars 口径一致）。
- 加法天然不幂等，堵最常见的重复导入：指纹只由条目集算出
  （sha256，条目顺序无关，与起止区间、导出时间无关——同一批
  数据换区间重导出仍是同一份传输）；SQLite 新增回执表
  daily_import_receipts（主键即指纹），写库与记回执在同一事务
  内完成（apply_daily_import），指纹已存在时整包拒绝写入、
  报告 already_imported、返回码仍为 0（重复导入是成功的
  no-op，不是错误，调用方以报告为准）。无回执能力的旧仓库
  退化为直接加法合并并报告 receipt_guarded 为 False——生产
  SQLite 仓库恒有回执能力，此退化只影响测试替身。
- Service 新增 export_daily_detail / preview_daily_import /
  import_daily_detail（导出先 flush 再读日表，与 daily_totals
  同款理由；预览不 flush、不写库、不记回执，重复预览不会被
  回执挡住；导入先校验、再 flush、查回执、原子写库；日仓缺失
  时导入报 ValueError，不静默丢弃传输）。
- CLI 新增 daily-export / daily-import 子命令（区间缺省语义与
  daily 同款：双端皆无取全部有记录的天、只给一端取同侧极值；
  daily-import 支持 --dry-run，非法载体返回码 2 且零写盘）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase11_daily_transfer.py`
  （载体往返与排序、严格校验整包拒绝、指纹与区间 / 导出时间
  无关、加法合并非 max、min 忽略 0、Service 导出 → 预览 →
  导入求和与重复导入 no-op、预览不写盘、非法导入零写盘、
  CLI 导出 / 干跑 / 导入 / 重复导入 / 非法文件、ADR 立项）。
- ruff check 本轮文件通过（项目 .venv 内 pin 的 ruff；
  注意：goal 隐藏 venv 的新版 ruff 会对既有文件误报 TRY004，
  非本轮引入，权威校验以项目 .venv 为准），ruff format
  本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 goal 隐藏 venv 的 qtlibs 以补 libEGL）
  与基线逐项比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做设置页 QML 入口（导出 / 导入卡片、预览确认对话框）：
  属 Phase 11-part2 候选，本轮只落领域 + Service + CLI，
  与 Phase 6-part1（先 CLI、后 QML，见 ADR-131 / ADR-135）
  同款节奏。
- 不做多设备水位同步：回执只防“同一文件重复导入”，不防
  “同一设备两次导出区间重叠的不同文件”（指纹不同，是不同
  传输）——调用方导出时应选不重叠的区间；真正的设备维度
  增量同步仍属后续立项，ADR-131 的原话至今有效。
- 不做加法导入的回滚：导错文件无法靠“再导一次”撤销（加法
  没有减法逆操作），调用方导入前必须先用预览核对区间与
  changed_rows；CLI daily-import 不设 --backup-to——备份的日
  明细同样只能加法导入，起不到回滚作用，设了反而误导。
- 不改累计快照 / 增量快照 / 恢复 / 水位一行业务语义；不改
  日表 add_daily_batch 的内部 flush 路径（内部落库不是传输，
  不记回执）；不改 SettingsPage；不碰 fork 试算分支与 main
  分支；不动三仓中的另外两仓（open-typing-texts /
  ott-source-hub）。

## 后续

- Phase 11-part1 完成；设置页 QML 入口（预览 + 确认后导入）
  与多设备水位同步属下一阶段候选。
- 日行字段或榜单口径变更时，载体校验、指纹、加法合并、
  预览与 CLI 四路必须同口径，本轮测试即为该一致性的回归锁。
