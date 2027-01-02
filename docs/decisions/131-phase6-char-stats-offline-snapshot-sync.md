# ADR-131: Phase 6-part1——字符统计离线快照同步（无服务器载体）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 5 已收口（ADR-130）。ARCHITECTURE.md 后续方向表的中优先级项
是“远端同步字符统计 / AI Typing Coach”。实地核查发现同步方向已有
三处 dormant  scaffolding，却没有一条可用链路：

- `CharStat.merge()`（max 语义）没有任何调用方；
- `char_stats` 表的 `is_dirty` / `last_synced_at` 列只写不读
  （save 一律置 `is_dirty=1`、`last_synced_at=NULL`，没有任何查询
  读它们）；
- 没有导出、导入、传输中的任何一环。

本轮不直接上“远端同步”（那需要传输端点、身份、冲突协议，远超
一轮体量，且与“不依赖额外服务器资源”的目标相冲突），而是先落
一个完整可用的子系统：离线快照同步——导出快照 JSON 文件，用户
用自己已有的通道（文件拷贝、网盘、U 盘）搬到另一台设备导入合并。
传输通道不在本模块内，载体与合并语义是本轮的全部交付。

## 决策

- 新增纯领域模块 `src/backend/domain/services/char_stats_sync.py`
  （无 Qt、无 IO）：`snapshot_to_dict`（按码点排序、原始累计字段）、
  `snapshot_from_dict`（严格校验）、`merge_stats`（复用
  `CharStat.merge()`，只返回受影响条目）。
- `CharStatsService` 新增 `export_snapshot()` / `import_snapshot()`：
  导出先 flush 再读库全集（`get_all()` 只含会话缓存，漏掉库里
  从未 warm 的字）；导入先整包校验再写盘，合并后批量写回并
  刷新会话缓存；会话级慢字缓存不受影响。
- 新增离线 CLI `scripts/char_stats_sync.py`（export / import，不
  import Qt）：与应用内路径共用同一纯函数，保证两条路行为一致；
  import 先读文件整包校验再开库，非法快照返回码 2 且零写盘。
- 快照格式定为 schema_version=1（见模块 docstring）：条目用原始
  累计字段 `totalMs`，不用 `CharStat.to_dict()`——后者只给四舍五入
  的 avgMs，丢 totalMs 后无法再合并，往返失真。

## 合并语义与取舍（本决策的核心）

- 同字取两边累计值的极值（`CharStat.merge()` 既有语义）：计数、
  错误数、totalMs 取 max，min/max 取极值，lastSeen 取最新。
- 因此重复导入同一文件是幂等的（报告 `changed=0`），绝不会重复
  计数；代价是跨设备合计是下限而非求和——两台设备各打 100 次，
  合并后仍是 100 次而非 200 次。
- 真正的求和需要带设备维度的增量同步（按设备隔离的脏行 +
  last_synced_at 水位），`is_dirty` / `last_synced_at` 现状（只写
  不读、save 全量标脏）撑不起它；本轮不谎称“已求和”，增量同步
  留待后续立项，届时再设计设备标识与水位推进。
- 校验失败整包拒绝，不做部分合并；未知键忽略（前向兼容），
  但缺失必填键、类型错误（含 bool 冒充 int、NaN）、负数、
  错误数超总数、重复单字、超 10 万条一律拒绝。

## 附带修正（激活死代码时发现）

- `CharStat.merge()` 的 min 合并条件旧为
  `other.min_ms < self.min_ms`：自身 `min_ms==0`（accumulate 只在
  正确击键时更新 min，故 0 表示“尚未正确击键”）时恒假，传入的
  真实最小值永远合并不进来。修正为
  `self.min_ms == 0 or other.min_ms < self.min_ms`。此前 merge
  无调用方、无测试，此缺陷只在同步链路激活后才影响真实数据，
  故随本轮一并修正并加回归测试，不另立项。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 68 测全过：`test_char_stats_sync.py`（29 测：往返、
  14 组非法载荷、合并语义、幂等、服务级跨库、CLI 往返与非法
  零写盘）+ 既有字符统计四组（repository / sorting / adapter /
  weak_practice_service）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试与 Phase 5-part11 基线逐项比对（见提交信息），无新增失败。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做远端传输（无服务端点、无账号、无自动同步）：本轮只是离线
  载体，ARCHITECTURE.md 后续方向表的中优先级“远端同步”仍算
  未立项，只标注离线载体已落地。
- 不做增量同步（不动 `is_dirty` / `last_synced_at` 的读写语义）：
  现状全量标脏，改水位语义需另立项。
- 不做 QML 入口与 Bridge 槽：导入/导出是低频运维操作，CLI 已
  构成完整可用闭环；界面入口按后续需求立项，不为本轮硬塞一
  个薄弱字页改动（页面 100 行预算不动）。
- 不动三仓（open-typing-texts / ott-source-hub）与 main 分支；
  本轮只改 typetype 的 dev/overhaul，提交只留本地。

## 后续

- Phase 6-part1 完成；下一轮按新需求立项（增量同步、AI Typing
  Coach、更细粒度学习分析均为候选，不沿用 Phase 5-part 编号
  之外的旧编号——本轮起用 Phase 6-part 编号）。
- 快照格式升级时 schema_version 递增，旧客户端读到未知版本
  必须整包拒绝，不得静默按 v1 解析。
