# ADR-017: 成绩指标注册表

<!-- 状态: accepted | 决策日期: 2026-10-24 | 最后验证: 2026-10-24 -->

## 背景

新增一个统计维度此前要改至少 7 处（分析 E2）：SessionStat 字段 +
TypingService 累积 + TypingAdapter 信号/属性 + Bridge 代理 + ScoreGateway
双格式 + 历史 dict 手工拼键 + QML 展示。两份手工拼的输出 dict（历史记录
与分片快照）键集合与取整口径已经漂移：历史记录有 wordTypingRate /
biaoDingCount 而无 accuracy / effectiveSpeed，分片快照反之；历史记录派生值
取整 2 位，分片快照原样输出。漏改一处即口径不一致（ADR-006 成绩格式统一
即此类事故的治理）。

## 决策

新增纯领域层模块 `src/backend/domain/metrics.py`（无 Qt 依赖）：

- `Metric`：一条指标定义 = 取值函数 + history_key / slice_key（None 表示
  不进入该份输出）+ 双格式渲染精度 + 展示元数据（label / unit）。
- `METRICS`：注册表，顺序即历史记录 dict 的键顺序。
- `build_history_record(ctx, date, slow_chars)` /
  `build_slice_stats(ctx, slow_chars)`：两份输出均由注册表生成。
- `MetricContext`：取值上下文（SessionStat + TypingState 峰值三元组 +
  word_typing_rate）；峰值仍由 TypingState 在会话中维护，SessionStat 上的
  peak_* 字段仅为完成时回填快照，不作为取值来源（现状保留）。

TypingService.get_history_record 与 TypingAdapter._last_slice_stats 改为调用
构建器；两份输出的键集合、取值、取整口径与旧手工 dict 逐项一致（测试
test_metrics_registry.py 锁死），仅分片快照的键顺序随注册表走（内存快照，
消费方均按键取值，无顺序依赖）。

## 不做

- 不改 QML 展示：Qt Property + notify signal 的逐值绑定仍需每值一个
  Property，注册表不替代绑定层；展示元数据（label/unit）先备而不用，
  待 Phase 4 UI 组件化时由 QML 按注册表驱动行渲染。
- 不动峰值归属：TypingState 与 SessionStat 两处峰值字段的重复现状保留，
  归属收敛留待 Phase 2 引擎事件溯源重写时一并处理。
- 不动 ScoreGateway / 历史文件格式：键名与取值不变，下游零感知。

## 后果

新增指标 = 注册表加一条（+ 需要展示时 QML 加一行）。测试
test_new_metric_registered_once_flows_to_both_outputs 锁死该性质。
