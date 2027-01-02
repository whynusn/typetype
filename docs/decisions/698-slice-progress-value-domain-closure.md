# ADR-698: 分片进度恢复值域收口——快照/达标次数/指标恢复清洗单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/slice_snapshot.py`（新清洗单点）、
> `application/session_context.py`（恢复收口）、
> `application/gateways/score_gateway.py`（聚合入口同口径）、
> `presentation/adapters/typing_adapter.py`（代理瘦身）、
> `presentation/bridge.py`（起始片恢复比较）。承接 ADR-697
> 已知局限「快照数值合法性不在聚合层校验」。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，Linux/macOS 红为已知
> （修复在未推积压内），Copilot 评审仅额度不足说明、无新
> 意见；texts PR #2 绿，hub PR #2 schema/hub-checks 红为
> 已知（schema 修复 f2fb7b6 未推、verify 无签名治理例外）。
> voyager SSH 连接关闭，待推积压不变，下轮先补推。

## 背景

分片进度 JSON 的四路恢复数据（`slice_stats` 成绩快照、
`slice_pass_counts` 达标次数、`slice_metrics` per-slice
指标、`metrics` 标量指标）此前由 TypingAdapter 原样直灌
SessionContext 私有字段，无任何值域清洗。探针实测毒化
输入的崩溃面：

- 快照条目非 dict / 缺键 / 字符串 speed：`get_slice_status`
  抛 TypeError/KeyError/ValueError；NaN speed 展示
  `nanCPM nan%`；综合成绩聚合缺键 KeyError、字符串计数
  TypeError（ADR-697 只修了公式，未修输入）。
- 达标次数为字符串：`check_slice_result` 比较抛 TypeError；
  收集时 `+= 1` 同样抛。
- 阈值为字符串：达标判定比较抛 TypeError；NaN 阈值判定
  恒 fail（用户永远达不了标且无提示）；降幅为字符串：
  `decrease_metrics_on_fail` 抛 TypeError。
- per-slice 指标条目非 dict：恢复当前片时
  `AttributeError: 'str' object has no attribute 'get'`，
  且旧测试把「原样存入」当预期锁死。
- 起始片 `current_slice`/`total_slices` 为字符串时 bridge
  恢复比较直接抛错。
- 毒化值随下一次保存写回进度文件永久驻留，不自愈。

历史记录/totals 已由 ADR-681 同口径收口，分片进度是同类
持久化面里漏网的一处。

## 决定

1. **清洗单点 `utils/slice_snapshot.py`**：合法数据逐字
   不变（含快照键序与 ADR-696 合法 0 阈值）。
   - `sanitize_slice_stats`：非 dict 回 None（该片无成绩）；
     计数键 `clamp_count`、指标键非负 `clamp_metric`，缺键/
     非法填 0 补全为 `build_slice_stats` 完整形状，消费者
     不再缺键；`slowChars` 有界净化（100 条）；未知键只保留
     有界标量（前向兼容），嵌套结构丢弃；bool 不算数值。
     键集合与 domain.metrics 注册表 slice_key 对齐，收口
     测试锁死，注册表新增指标必须同步此处。
   - `sanitize_slice_metrics(value, base)`：以当前生效值为
     底，缺键/非法（字符串/NaN/巨数）保留 base——阈值钳成
     0 会静默关掉达标门、NaN 会恒 fail，都不如生效值；
     连达标次数钳到面板同款 [1, 9999]；`on_fail_action`
     只认 retype/none/shuffle；自动降击只认 bool。
   - `sanitize_pass_count`：`clamp_count`。
2. **恢复收口到状态拥有者**：`SessionContext.restore_progress`
   统一四路恢复（越界忽略、非 list 整体忽略、恢复顺序与
   旧口径一致：标量 metrics → 达标次数 → per-slice 指标
   并应用当前片 → 成绩快照）；`apply_metrics_dict` 同走
   清洗且非 dict 忽略。TypingAdapter 只做代理，不再直写
   SessionContext 私有字段（DX：恢复逻辑与状态同处）。
3. **综合成绩聚合入口同口径**：ScoreGateway 两份渲染先经
   `_clean_slice_stats` 清洗（非 dict 丢弃），全毒化回空串；
   快照直传（QML/恢复）不再绕过清洗。
4. **bridge 起始片恢复**：`current_slice`/`total_slices`
   经 `finite_int` 后再比较。

## 验证

- 新增收口测试 8 则
  （`test_adr698_slice_progress_value_domain_closure.py`）：
  键集合与注册表锁死、合法快照往返逐字不变、毒化快照
  补全有限、非 dict 条目无成绩、达标次数/指标恢复清洗、
  合法 0 阈值保留 + 连达标钳制、聚合容毒化、巨数封顶。
- 旧断言同步：`test_typing_adapter` 5 则（快照补全形状、
  非 dict 指标保持生效值、on_fail_action 合法枚举）。
- ruff / 分层 / 动态执行 / ADR 索引检查与全量测试
  结果见提交信息。无界面变化。

## 已知局限

- 清洗只在恢复/聚合边界，下一次保存时毒化值才被清洗后
  的值覆盖自愈；不做启动全文件扫描。
- 快照未知键只保留有界标量，未知嵌套结构恢复时丢弃
  （与 ADR-681 历史记录同口径）。
- 进度文件其余字段（title/preview/advance_mode/shuffle_seed
  等）不在本轮口径内，各有既有守卫或留作后续候选。
