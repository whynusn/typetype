# ADR-701: 分片指标偏好 / 源状态读回值域收口——清洗单点与防串源

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/slice_snapshot.py`（偏好清洗单点）、
> `integration/slice_metrics_prefs_store.py`（读/写出口）、
> `integration/source_status_store.py`（状态清洗单点 + 读/写出口）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内）；voyager SSH 连接关闭，
> 待推积压不变，下轮先补推。

## 背景

ADR-700 已知局限留下的探针候选 4：两个 JSON store 读回
仍原样透传。探针实测单字段毒化：

- 偏好 `key_stroke_min=10**400`、`speed_min` 为字符串、
  `accuracy_min=NaN`、`pass_count_min`/`on_fail_action`
  为 list、`condition_on`/`auto_decrease_enabled` 为
  字符串全部直达 QML；未知嵌套键随下一次保存写回驻留。
- 源状态 `state`/`message` 为容器、时间戳巨数/字符串/
  NaN（QML `new Date(last_success_at * 1000)` 展示
  Invalid Date）、`consecutive_failures` 为字符串、
  `refresh_policy.mode` 为 list 且 interval 巨数直达
  QML，`update` 后毒化字段（last_success_at、
  refresh_policy、repo_url）原样写回永久驻留。
- `list_all` 认文件内容里的 authority：文件内容冒充
  他方 authority 时映射里出现串源的空状态。

## 决策

1. **偏好清洗单点** `sanitize_slice_metrics_prefs`
   （slice_snapshot）：完整形状以 defaults 补全，指标
   值域复用 ADR-698 `sanitize_slice_metrics`（非法保留
   defaults、不钳 0 关门）；`condition_on` 只认 bool，
   缺键/非 bool 由清洗后指标按 ADR-696 口径推断；
   未知键丢弃；合法偏好逐字不变（含键序与合法 0 阈值）。
   Store 读出口（磁盘/暂存）与写入口（save）同口径，
   毒化入参不落盘、不暂存驻留，三方合并 baseline 仍为
   清洗后加载结果。
2. **源状态清洗单点** `sanitize_source_status`
   （source_status_store）：authority 以请求方为准；
   state 只认 unknown/ok/failed；时间戳只认有限 epoch
   秒（9999 年内，同 ADR-700）否则 None；文本字段只认
   str 且有界 4096、孤立代理换 U+FFFD；
   consecutive_failures 钳计数値域；refresh_policy
   归一枚举 + interval 钳一年；未知键丢弃；合法状态
   逐字不变。get（磁盘/暂存）、list_all、_mutate、
   _write 全出口同口径，update 不再写回毒化字段。
3. **防串源**：`list_all` 只认内容 authority 与文件名
   哈希一致的文件，冒充/损坏归属不进映射。

## 验证

- 收口测试 9 则（`tests/test_adr701_prefs_status_closure.py`）：
  合法逐字不变（偏好/状态各一）、毒化偏好清洗、
  condition_on 推断、save 入口清洗、毒化状态读清洗、
  list_all 防串源、update 不写回毒化。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 清洗只在读/写出口，下一次保存时毒化值才被覆盖自愈；
  不做启动全目录扫描（同 ADR-698/699/700）。
- 未知键读侧丢弃：未来版本新增字段在旧版本读-改-写时
  丢失，与既有落盘口径一致。
- llm 流式响应形状、update_checker 超长版本段仍为
  后续探针候选。
