# ADR-059: OTT SDK 抽取第三十八批——物化结果聚合纯核心（Phase 3b-part38）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

ADR-058（实例端点合并）落地后，
`integration/ott_federation_provider.py` 里
`list_all_entries` 的逐源循环与 `refresh_source` 的单源分支
仍是同一段纯计算：按每源物化结果（条目列表或 None）
分类成功/失败 authority 并拼接条目。该分类不碰网络、
缓存与客户端构造，只做列表运算，符合 ott_sdk 收敛口径；
两处调用方共用同一纯函数后，`None` 与空列表的口径
（网络不可用 vs 成功但 0 条）不再有两处漂移的风险。

## 决策

- `ott_sdk/federation.py` 新增 `aggregate_materialized(
  results)`，接受 `(authority, entries | None)` 序列，返回
  （成功 authority、失败 authority、聚合条目）三元组：
  结果为 None 的源计入失败；其余源计入成功并按结果顺序
  拼接条目（含空列表）；入参条目本身不复制、不改动，
  返回的新列表只含原条目对象引用。
- `integration/ott_federation_provider.py` 改为薄壳：
  `list_all_entries` 只剩逐源 `materialize` 调用、聚合后的
  `_finalize` 与结果记账；`refresh_source` 只剩单源
  `materialize` 调用与结果记账，单源时聚合结果即
  materialize 的条目（None 时为空列表）。去重与屏蔽过滤
  仍由聚合后的 `_finalize` 统一做，不在聚合内重复；
  `refresh_source` 的单源结果已在 materialize 内 finalize 过，
  聚合本身不再重复 finalize，与原顺序一致。
- `tests/test_ott_sdk_federation_aggregate.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：混合结果顺序 /
  None 计失败与空列表计成功 / 单源 refresh 口径 /
  空输入 / 生成器输入。
- 调用方另以一次性冒烟脚本验证（未入仓）：用
  `object.__new__` 绕开 `OttFederationProvider.__init__`
  构造最小对象，桩 `materialize` 返回混合结果，断言
  `list_all_entries` 与 `refresh_source` 的 ok/failed 记账与
  返回条目均与原分支一致。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- None 与空列表严格区分：None = 源不可用计失败，
  空列表 = 成功但 0 条计成功，原循环与单源分支均如此。
- 聚合不去重、不做屏蔽过滤：去重与屏蔽仍在调用方
  `_finalize` 一处，聚合只做分类与拼接。
- 条目对象按引用拼接，不复制：调用方后续对条目的
  原地装饰发生在 materialize 内、聚合之前，与原顺序一致。
