# ADR-045: OTT SDK 抽取第二十四批——快照存储写路径纯核心（Phase 3b-part24）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-027（快照目录读取模型）落地时明确把“磁盘遍历、物化与
策略到期判定”留在调用方。复查 `entry_snapshot_store.py`
发现写/调度路径里一块更小、更干净的纯计算段先行可抽：
快照目录名/文件名、保留条数钳制、写盘 payload 组装与
`last_checked_at` 解析、prune 删除集、interval 到期判定。
它只做字符串/哈希/dict/数值运算——不碰磁盘遍历、原子写、
目录清理与 `RefreshPolicy` 对象；与 federation（ADR-036）
“纯核心只算、状态与执行由调用方留”的模式一致。本批把
ADR-027 表述中“物化与策略到期判定仍在调用方”收窄为
“磁盘遍历、原子写与目录清理仍在调用方”，纯判定部分
归 ott_sdk。

## 决策

- `ott_sdk/snapshot_store.py` 新增（判定逻辑、容错口径与返回形状零改动）：
  - `authority_dir_name(authority)`：sha256 hexdigest 前 12 位。
  - `snapshot_file_name(entry_id)`：`f"{entry_id}.json"`。
  - `normalize_prune_limit(max_per_source, default)`：
    `max(1, max_per_source or default)`，调用方显式值优先
    （falsy 时回退 store 默认值），下限 1。
  - `build_snapshot_payload(entry, captured_at, policy_dict,
    next_refresh_at, fingerprint=None, last_checked_at=None,
    previous=None)`：entry 原字段 + `captured_at` +
    `refresh_policy` dict + `next_refresh_at`；`fingerprint`
    非 None 时写 `snap_fingerprint`；`last_checked_at` 解析
    逐行复刻原 `save`：显式 > entry 自带 > 旧快照
    `last_checked_at`（缺失时回退其 `captured_at`）> 无旧
    快照时本次 `captured_at`；解析出非数值时不覆盖
    （entry 自带非数值时展开原值保留，entry 无该字段且旧
    快照两字段皆无时字段缺失）。
  - `select_prune_victims(sorted_entries, limit)`：已排序列表
    的 `[limit:]` 段；`select_stale_prune_victims(sorted_entries,
    live_ids, limit)`：先滤 live 再取 `[limit:]` 段，live 条目
    永不删除。入参须已按 `ott_sdk.snapshot.sort_snapshots`
    排好序（`captured_at` 倒序）。
  - `is_snapshot_due(policy, next_refresh_at, now)`：模式按
    `RefreshPolicy.from_dict` 口径归一化（非 dict → on_demand、
    非法模式 → on_demand），仅 interval 模式且到期时间为数值
    且 ≤ now 时到期；static / on_demand 永不返回。
- `integration/entry_snapshot_store.py` 改为薄壳：`_dir` /
  `_path`、save 的 payload 段、prune / prune_stale 的删除集、
  due_for_refresh 的单条判定全部转发 ott_sdk；`_authority_hash`
  保留为兼容别名（`tests/test_entry_snapshot_store.py` 仍导入
  它）；磁盘遍历、原子写与目录清理不动。save 的旧快照读盘
  分支口径不变：只在显式与 entry 自带检查时间皆无时才读
  旧快照。
- `tests/test_ott_sdk_snapshot_store.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：目录名哈希前缀、
  保留条数钳制、payload 组装与检查时间解析顺序（含旧快照
  两字段皆无、entry 自带非数值两组边缘口径）、prune /
  stale-prune 删除集、interval 到期判定。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 目录名哈希不可逆：读路径仍靠快照内冗余 `_authority`
  字段反查，本批不改变该结构。
- `normalize_prune_limit` 的 falsy 回退：显式传 0 与传 None
  同等回退默认值，与原 `or` 语义一致。
- entry 自带非数值 `last_checked_at` 时 payload 保留展开原值
  （原 `{**entry, ...}` 展开所致），不回退旧快照、不覆盖。
- `select_*` 不自己排序：调用方 `list()` 已按
  `sort_snapshots` 排好序，删除集语义依赖该顺序。
- `is_snapshot_due` 只认模式与到期时间：`next_refresh_at`
  的计算（static 为 None）仍由调用方按 `RefreshPolicy` 算好
  传入，本函数不 import 配置层。

## 不做

- 磁盘遍历、原子写、目录清理未动：`list` / `list_all` /
  `get` / `clear_cache` / `clear_authority` 保持原实现。
- `RefreshPolicy` 对象本身未动：ott_sdk 只消费其 `to_dict()` /
  `next_refresh_at()` 的结果与 `from_dict` 的模式归一化口径。
- 快照目录服务层（`snapshot_catalog_service.py`）未动。
