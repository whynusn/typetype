# ADR-048: OTT SDK 抽取第二十七批——联邦条目装饰与终态过滤纯核心（Phase 3b-part27）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-044（联邦 endpoint 排序与 profile 声明）落地后，
`integration/ott_federation_provider.py` 里仍剩两块不碰网络、
不碰客户端状态的纯计算：`_decorate_entries`（为 client 产出条目
补 authority / _source_type）与 `_finalize`（去重 + 屏蔽
content_hash 过滤，`list_all_entries` / `materialize` 的共用
终态）。前者只做字段补写——`_authority` 恒覆盖、
`_source_type` 仅在调用方传入非空且条目未声明时补写、
`authority` 仅在条目未声明时补写，非 dict 条目跳过；后者只做
过滤与首次胜出去重——content_hash 在屏蔽集中的条目丢弃，
其余按 `_authority:entry_id` 首次胜出、顺序不变，返回新列表。
与 ADR-044 的模式一致：本批把这两段收进 ott_sdk，调用方只剩
client 类型到 source_type 的映射查表与屏蔽集读取。

## 决策

- `ott_sdk/federation.py` 新增（判定逻辑与返回形状零改动）：
  - `decorate_entries(entries, authority, source_type)`：原地修改，
    口径与原 `_decorate_entries` 逐行一致；`_repo_*` 归属字段
    不在本函数内（见“有意保留的边界口径”）。
  - `finalize_entries(entries, blocked)`：屏蔽过滤 + 首次胜出
    去重，顺序不变；入参条目本身不复制、不改动。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_decorate_entries` 只剩 `_SOURCE_TYPE_OF_CLIENT` 查表后转发，
  `_finalize` 只剩屏蔽集读取后转发；`_decorate_with_repo_meta`
  的订阅归属注入（`_repo_*` / `_source_label`）仍在调用方。
- `tests/test_ott_sdk_federation_entries.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：装饰补写与已声明
  字段保留、source_type 为 None 时不补写、非 dict 条目跳过、
  屏蔽过滤、首次胜出去重、跨 authority 同 entry_id 不去重、
  空输入与无屏蔽集。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `decorate_entries` 的 `_authority` 恒覆盖，即使条目已声明
  `_authority` 也不保留旧值；`_source_type` / `authority` 则
  相反——已声明即保留。这是原实现的不对称口径，不得“统一”
  为全覆盖或全保留。
- `finalize_entries` 的去重键是 `_authority:entry_id` 字符串
  拼接：缺 `_authority` 的条目按空 authority 分组，缺
  `entry_id` 的条目按空 entry_id 分组——同组多条只留首条，
  不得改为按对象身份或 content_hash 去重。
- 屏蔽过滤只看 `content_hash` 是否在屏蔽集中：缺
  `content_hash`（`None`）的条目不被屏蔽，不得把“无哈希”
  当作“应屏蔽”。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py`，14 项通过。
- 全量（排除 Qt 界面测试与 15 个因本机 libEGL 缺失无法
  收集的 Qt 适配器测试模块，见下）：25 failed、1179 passed、
  4 skipped；与 part26 基线（33 failed）比对无新增失败——
  缺失的 8 项恰为被排除的 Qt 模块在 part26 中的失败
  （`test_local_article_adapter` 4 项、
  `test_worker_signal_delivery` 3 项），另 1 项
  （`test_ott_cross_repo_compatibility`）本轮通过，属既有
  波动而非回归。
- 联邦相关的既有失败 `test_builtin_default_source.py` 3 项
  已用 `git stash` 在干净 HEAD 上复现（httpx InvalidURL
  环境性失败），与本批无关。
- 环境说明：`hidden_files/qtlibs/` 下的 libEGL 软链目标已被
  VM 替换清空，本轮 Qt 模块无法收集属环境退化，非代码问题；
  临时用 mesa 的 `libEGL_mesa.so.0` 软链补名亦失败
  （缺 `eglQueryString` 符号），未改动 qtlibs 目录。
