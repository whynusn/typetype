# ADR-060: OTT SDK 抽取第三十九批——详情屏蔽判定纯核心（Phase 3b-part39）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

ADR-052（屏蔽 content_hash 集）落地后，
`integration/ott_federation_provider.py` 里
`get_entry` 与 `get_segment` 仍各有一段逐字重复的屏蔽分支：
详情取到后判其 `content_hash` 是否在屏蔽集中，命中则视为
不存在。该判定不碰网络、缓存与客户端构造，只做一次集合
成员判断，符合 ott_sdk 收敛口径；两处共用同一纯函数后，
“详情屏蔽”口径不再有两处漂移的风险（`_finalize` 的列表
过滤仍是另一条路径，见下）。

## 决策

- `ott_sdk/federation.py` 新增 `is_blocked_detail(detail, blocked)`，
  详情非空且其 `content_hash` 在屏蔽集中返回 True，其余返回
  False：None 详情不计屏蔽、缺失 `content_hash` 时取 None
  不命中字符串屏蔽集、空屏蔽集恒不屏蔽；入参详情不改动。
- `integration/ott_federation_provider.py` 改为薄壳：
  `get_entry` 与 `get_segment` 仍先判 None（无此条目 / 无此
  分段），再调 `is_blocked_detail` 判屏蔽，屏蔽集读取仍在
  调用方；两方法的返回顺序与原分支一致。
- `tests/test_ott_sdk_federation_blocked_detail.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：命中 / 未命中 /
  None 详情 / 缺失 content_hash / 空屏蔽集 / 入参不改动。
- 调用方另以一次性冒烟脚本验证（未入仓）：用
  `object.__new__` 绕开 `OttFederationProvider.__init__`
  构造最小对象，桩客户端返回屏蔽 / 未屏蔽 / None 三种详情，
  断言 `get_entry` 与 `get_segment` 的屏蔽、放行与 None
  口径均与原分支一致。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- None 详情不计屏蔽：本函数只答“命中屏蔽清单否”，
  调用方仍先判 None 再判屏蔽，与原两分支顺序一致，
  不把“无详情”与“被屏蔽”合并成同一返回值。
- `finalize_entries` 的列表过滤（屏蔽 + 去重）不受影响：
  本函数只服务单条详情 / 分段的“视为不存在”分支，
  不替代列表终态过滤。
- detail 非 dict 时沿用原 `.get` 口径：调用方传入的详情
  恒为 dict，此处不另加容错分支。
