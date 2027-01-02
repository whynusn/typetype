# ADR-049: OTT SDK 抽取第二十八批——联邦订阅归属注入纯核心（Phase 3b-part28）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-048（联邦条目装饰与终态过滤）落地后，
`integration/ott_federation_provider.py` 的
`_decorate_with_repo_meta` 里仍剩一段不碰网络、不碰客户端状态的
纯计算：按调用方维护的 `_authority_meta[authority]` 给条目注入订阅
归属字段——`_repo_id` / `_repo_name` / `_repo_url` /
`_repo_max_entries` / `_repo_trust_state`（订阅源级归属）、
`_source_label`（源级显示名）、`_source_type` 回退与
`_refresh_policy` 条件注入。UI 按 authority 分组展示时依赖这些
动态分组键（见 AGENTS.md 开源文库组头语义），但注入本身只是
字段补写，与网络、缓存、客户端构造无关，符合 ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `apply_repo_meta(entries, meta)`
  （判定逻辑与返回形状零改动，原地修改）：
  - meta 为空时不做任何事；非 dict 条目跳过。
  - `_repo_*` 恒按 meta 缺省值覆盖：`repo_id` / `repo_name` /
    `repo_url` / `repo_trust_state` 缺省 `""`，
    `repo_max_entries` 缺省 `0`。
  - `_source_label` 按 meta `source_label` → 条目 `source_label` →
    条目 `source_key` → `""` 回退。
  - `_source_type` 按 meta `source_type` → 条目已有
    `_source_type` → `""` 回退。
  - `_refresh_policy` 仅当 meta 值为非 None 时写入；为 None 时
    保留条目已有值，不清除。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_decorate_with_repo_meta` 只剩 `_decorate_entries` 转发与
  `_authority_meta` 读取，归属注入转发给 `apply_repo_meta`。
- `tests/test_ott_sdk_federation_repo_meta.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：全量填充与旧值覆盖、
  缺键缺省值、label / type 回退链、None refresh_policy 保留已有值、
  空 meta 不动、非 dict 条目跳过。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `_repo_*` 是恒覆盖而非“仅未声明时补写”：条目已有旧
  `_repo_id` 也会被 meta 值（或缺省 `""` / `0`）覆盖，与
  `decorate_entries` 对 `_source_type` / `authority` 的保留口径
  不同，不得“统一”为保留。
- `_source_label` 的回退链含 `source_key`：meta 与条目
  `source_label` 均空时才取 `source_key`，三者皆空才落 `""`。
- `_refresh_policy` 的 None 语义是不写而非清除：meta 显式为
  None 时条目已有 `_refresh_policy` 保持不变，不得改为删除键。
- 空 meta（`{}`）是整体不动：不得把空 meta 当作“用缺省值
  覆盖一遍”——调用方在 meta 缺失时本就提前返回，本函数复现
  该口径。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py`，19 项通过。
- 全量（仅排除 `tests/ui_probe`）：25 failed、1453 passed、
  4 skipped；失败集与 part27 基线（`hidden_files/full_run_part27.txt`）
  逐项比对 diff 为空，无新增失败；通过数高于 part27 的 1179
  是收集范围差异（part27 另排除了无法收集的 Qt 模块，本轮
  仅排除 ui_probe，相关 Qt 模块本轮可收集且通过）。
  联邦相关既有失败 `test_builtin_default_source` 3 项仍在失败集
  内（httpx InvalidURL 环境性，与本批无关）。
- ruff：新文件与改动模块 `ruff check` 全过、`ruff format --check`
  全过；`ott_federation_provider.py` 整文件 `ruff check` 报 1 项
  既有 E402（450 行中段导入，part15 旧代码，与本批无关，未改动）。
