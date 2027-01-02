# ADR-709: 练单器/本地文章当前段进度读回形状收口——毒化条目不再随 flush 写回驻留

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/segment_progress.py`（新单点）+
> `src/backend/integration/file_trainer_repository.py` +
> `src/backend/integration/file_local_article_repository.py`。
> 承接 ADR-698–708 读回/远端形状收口链：分片进度、快照、
> 偏好、源状态与 config.json 已收口，练单器与本地文章的
> 当前段进度文件（同形 `{id: {"current_segment": int}}`）
> 此前只验顶层 dict。开轮查 CI：typetype PR #55 远端仍
> 75e2d28，Linux/macOS 红为已知（修复在未推积压），
> Copilot 评审无新增；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（两进度文件同口径毒化）：

- 段号只验 `isinstance(int)`：`True`/`False`（bool 是 int
  子类）、负数、10**4000 巨数原样返回消费端，靠消费端
  clamp 才不崩；写入侧 `save_current_segment` 同样照单
  全收进暂存并落盘。
- 条目内未知字段（嵌套容器、十万字填充）、十万字键、
  五千条幽灵条目在每次 flush 读-改-写时原样写回——
  毒化条目永久驻留，把文件撑过 64 MiB 读上限后整份
  进度被隔离、全部段号丢失。
- 两仓储 `_read_progress` / `load_current_segment` /
  暂存逻辑逐字重复，清洗口径无单点。

## 决策

1. **清洗单点**（`utils/segment_progress.py`）：
   `clean_segment_index` 只认非 bool int、钳
   [1, 10^8]（文章段数 ≤ 正文物化上限 32 MiB、练单器
   组数 ≤ 词库条目上限 100 万，10^8 留数倍余量；
   负数钳 1 与消费端 clamp 同义）；float/str/容器回
   None 与旧读回口径一致。
2. **条目清洗**：`clean_segment_progress` 只留
   `{合法 id: {"current_segment": 段号}}`，未知字段
   丢弃、非 dict 条目/空键/超 4096 字键丢弃、条目
   ≤10000；`read_segment_progress` 统一有界读 +
   损坏隔离（ADR-673 口径不变）。
3. **两仓储共用**：`_read_progress` 改走单点，
   `load_current_segment` 直接取清洗后段号，
   rename/delete/flush 的读-改-写自动自愈毒化条目；
   `save_current_segment` 写入侧同口径清洗，非法
   段号/超长 id 不进暂存。合法数据逐字不变。

## 验证

- 收口测试 9 则
  （`tests/test_adr709_segment_progress_shape_closure.py`）：
  bool/非 int 拒绝、段号钳制、未知字段与坏条目丢弃、
  条目数封顶、两仓储毒化 flush 自愈、写入侧拒绝、
  合法进度往返不变。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 形状合法的幽灵条目（已删词库/文章的段号）在条目
  上限内仍保留：无法与「文件暂时不在」区分，强行
  按现有文件剪枝会在同步/移动期间误删进度；有界
  驻留可接受。
- 清洗只在读出口与写入侧：毒化值在下一次保存时
  自愈，不做启动全文件扫描（同 ADR-698–708 口径）。
