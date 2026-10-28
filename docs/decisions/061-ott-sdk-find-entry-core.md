# ADR-061: OTT SDK 抽取第四十批——按 entry_id 查找条目纯核心（Phase 3b-part40）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_federation_provider.py` 里
`_SourceClientBase.get_entry` 是 rule / script / bridge
三类客户端共用的基类方法：先调 `list_entries()` 取产出，
再按 `entry_id` 顺序查找首个命中者。该查找循环不碰网络、
缓存与客户端构造，只做一次线性匹配，符合 ott_sdk 收敛口径；
抽成纯函数后，三类客户端的“按 id 取条目”口径由一处承载，
不再散落在基类方法里（`get_segment` 的按条目取内容仍在
调用方，见下）。

## 决策

- `ott_sdk/federation.py` 新增 `find_entry_by_id(entries, entry_id)`，
  产出为 None（源不可用）时返回 None、按顺序首个
  `entry_id` 相等者胜出、无命中返回 None；只读查找，
  入参条目本身不复制、不改动。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_SourceClientBase.get_entry` 只剩 `list_entries()` 调用，
  查找与 None / 未命中口径由纯函数承载；rule / script /
  bridge 三类客户端经基类共用同一口径，无需各自改动。
- `tests/test_ott_sdk_federation_find_entry.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：命中 / 未命中 /
  None 产出 / 空列表 / 缺失 entry_id / 重复 entry_id 首个胜出 /
  入参不改动。
- 调用方另以一次性冒烟脚本验证（未入仓）：桩
  `_SourceClientBase` 子类返回命中 / 未命中 / None / 空列表
  四种产出，断言薄壳 `get_entry` 的口径与原循环一致。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- None 产出与未命中同返回 None：本函数只答“找到哪条”，
  调用方不区分“源不可用”与“无此条目”，与原基类方法一致
  （源可用性的区分由 `list_entries` 的 None / [] 契约在上层
  另行承载，见 AGENTS.md 相关陷阱）。
- 条目非 dict 时沿用原 `.get` 口径：调用方产出的条目
  恒为 dict，此处不另加容错分支。
- `get_segment` 不受影响：它先经 `get_entry` 取条目再做
  本地切片，切片纯实现仍为 `slice_local_segment`（ADR-056），
  本函数只替代其中的查找一步。
