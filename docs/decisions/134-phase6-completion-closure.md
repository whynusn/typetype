# ADR-134: Phase 6 完成宣告——字符统计离线快照同步收口（Phase 6-part4）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 6 自 part1（ADR-131）起，按“无服务器载体、用户自选通道搬运”
的单一约定推进了 3 轮：part1 落全量导出 / 导入合并，part2 落增量
快照与同步水位，part3 落导入安全网（干跑预览 / 导入前备份 /
全量恢复）。part3 之后，导出 → 搬运 → 导入合并 → 增量传播 →
误导入恢复的闭环已完整，QML 与 Bridge 全程零改动。本轮不再抽取
新子系统：实地审计 Phase 6 的既定范围是否全部落地，把收口不变量
固化为自动化门禁，并宣告 Phase 6 完成；未完成或有意不做的项如实
列在“不做 / 后续”中，不以宣告掩盖。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part3 每轮一篇 ADR，编号 131–133 连续

| 轮次 | 落地内容 | ADR |
|:---|:---|:---|
| part1 | 纯领域快照模块（schema_version=1、原始累计字段 totalMs、按码点排序、整包严格校验、复用 CharStat.merge() max 语义且只返回受影响行）+ 服务 export_snapshot() / import_snapshot()（导出先 flush 读库全集、导入先校验再合并并刷新会话缓存）+ 离线 CLI export / import（不 import Qt，非法快照返回码 2 且零写盘）；附带修正 CharStat.merge() 在自身 min_ms==0 时恒假的 min 合并缺陷 | 131 |
| part2 | 快照新增 kind 键（full / delta，缺失视为 full、非法值整包拒绝，合并语义与 kind 无关）+ 仓库协议新增 get_dirty() / mark_synced()（is_dirty / last_synced_at 从只写不读变为增量水位）+ 服务 export_delta_snapshot()（先 flush 再读脏行，缺省推进水位、空增量不写水位）+ CLI export --delta [--no-mark-synced]；导入行经 save_batch 自动标脏，可向第三台设备传播 | 132 |
| part3 | 仓库协议新增 replace_all()（DELETE + INSERT 同一事务整表替换）+ 服务 preview_import()（干跑预览：同一校验与同一 merge_stats，报告 + changed_chars，不 flush、不写盘）/ restore_snapshot()（只接受全量快照，增量快照拒绝，缓存同步逐出）+ CLI import --dry-run / --backup-to（校验 -> 写备份 -> 合并，备份失败取消导入）/ restore；恢复行一律标脏，可经下一次增量导出继续传播 | 133 |

### 2. 闭环的另一端：双库端到端往返

收口门禁 `tests/test_phase6_closure.py` 用两个真实 SQLite 库跑通
整条链路，而非只断言文件存在：A 全量导出 → B 导入合并、重复导入
幂等（new=0、changed=0）；A 增量导出只含脏行、推进水位后再次导出
为空；B 导入增量后该行仍标脏（可继续向第三台设备传播）；B 干跑
预览与真实导入报告一致且零写盘；CLI import --backup-to 后 restore
精确回到导入前状态；服务与 CLI 双双拒绝用增量快照恢复（服务层
ValueError、CLI 层返回码 2），且拒绝时零写盘。

### 3. 链路文件与格式不变量

- 纯领域：`src/backend/domain/services/char_stats_sync.py`
  （snapshot_to_dict / snapshot_from_dict / merge_stats）。
- 服务：`CharStatsService` 的 export_snapshot /
  export_delta_snapshot / import_snapshot / preview_import /
  restore_snapshot 五个方法齐全。
- 仓库协议：`CharStatsRepository` 的 get_dirty / mark_synced /
  replace_all 在 SQLite 实现与 Noop 实现上均已补齐。
- CLI：`scripts/char_stats_sync.py` 的 export / import / restore
  三子命令与 --delta / --no-mark-synced / --dry-run / --backup-to
  四个标志齐全。
- 格式：schema_version 恒为 1、条目按码点排序、kind 缺失视为
  full、未知 kind 整包拒绝、恢复只接受全量快照。
- QML 与 Bridge 在 Phase 6 全程零改动：导入 / 恢复仍是低频运维
  操作，CLI 已构成完整可用闭环。

## 决策

- 宣告 Phase 6 完成：范围 = 字符统计离线快照同步（全量导出 /
  导入合并、增量快照与水位推进、导入安全网干跑 / 备份 / 恢复）。
  后续字符统计工作按新需求立项，不再挂 Phase 6 名下。
- 新增收口门禁 `tests/test_phase6_closure.py`（9 测）：ADR
  131–133 连续且 134 存在、纯领域与服务与仓库协议与 CLI 的链路
  表面齐全、双库全量往返与幂等、增量脏行与水位与再传播、干跑
  与真实导入一致且零写盘、CLI 备份与恢复往返与增量恢复拒绝、
  快照格式不变量。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `test_phase6_closure.py` 9 测 + part1 / part2 /
  part3 既有同步测试 + 字符统计仓库 / 排序 / 慢字 / 薄弱字服务既有组。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试与 Phase 6-part3 基线逐项比对（见提交信息），无新增失败。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做远端传输（无服务端点、无账号、无自动同步；且与“不依赖
  额外服务器资源”的目标相冲突，属下一阶段候选）。
- 不改 max 合并语义：求和式合并（设备维度增量协议）仍未立项，
  跨设备合计仍是下限而非求和，不得把本轮载体说成“已求和”或
  “已远端同步”。
- 不做快照签名：按 ADR-133 的信任模型，快照文件是用户自选通道
  搬运的本地文件，不当成不可信输入做验签；导入校验仍只保证格式
  与范围合法。
- 不做 QML 入口与 Bridge 槽：导入 / 恢复仍是低频运维操作，CLI
  已构成完整可用闭环；界面入口按后续需求立项。
- 不动三仓（open-typing-texts / ott-source-hub）与 main 分支；本轮
  只改 typetype 的 dev/overhaul，提交只留本地。

## 后续

- Phase 6-part4 完成；下一轮按新需求立项（远端传输、AI Typing
  Coach、更细粒度学习分析均为候选）。
- 快照格式升级时 schema_version 递增；恢复仍只接受全量快照，
  kind 枚举新增值时旧客户端读到未知 kind 必须整包拒绝。
