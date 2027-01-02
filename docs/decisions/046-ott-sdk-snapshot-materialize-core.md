# ADR-046: OTT SDK 抽取第二十五批——快照物化判定纯核心（Phase 3b-part25）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-027（快照目录读取模型）落地时把“物化”留在调用方，
ADR-045（快照存储写路径）又把写盘 payload 与 prune 删除集抽走
后，目录服务层 `snapshot_catalog_service.py` 里仍剩一块更小、
更干净的纯计算段：联邦物化逐条写快照时的“内容是否变了、
captured_at 该不该推进”。它只做字段选取、规范化哈希与数值
比较——不碰联邦抓取、快照读写、prune、源状态记录与策略解析；
与 federation（ADR-036）“纯核心只算、状态与执行由调用方留”
的模式一致。本批把 ADR-027 表述中“物化仍在调用方”收窄为
“联邦物化、快照读写、prune、源状态记录与调度到期判定仍在
调用方”，纯判定部分归 ott_sdk。

## 决策

- `ott_sdk/snapshot_materialize.py` 新增（判定逻辑、容错口径与
  返回形状零改动）：
  - `content_fingerprint(entry)`：展示/载入相关字段（title /
    preview / content / char_count（含 charCount 回退）/
    content_mode / current_revision_id / segment_count /
    segment_size_hint / source_label / category / tags（按 str
    排序））的规范化 JSON（sort_keys、default=str）sha256；
    captured_at、freshness 等装饰/元数据字段不进指纹。
  - `snapshot_unchanged(entry, existing)`：existing 为 None
    即无快照 → 已变；旧快照缺 `snap_fingerprint`（旧版本落盘）
    → 已变（本次 save 补写指纹，一次性）；指纹相同但归属元数据
    （_repo_id / _repo_name / _repo_url / _repo_max_entries /
    _repo_trust_state / _source_label / _source_type /
    _refresh_policy）缺失或变化 → 已变。
  - `next_captured_at(entry, existing, fingerprint, now)`：
    全新条目 → now；`snapshot_unchanged` 为真 → 保留旧
    captured_at；旧指纹等于调用方传入指纹（仅归属元数据变化
    的补写情形）→ 同样保留旧值；其余 → now。判定顺序与原
    `_next_captured_at` 一致。
- `application/services/snapshot_catalog_service.py` 改为薄壳：
  `_content_fingerprint` 保留为兼容别名；`_next_captured_at` /
  `_snapshot_unchanged` 转发 ott_sdk；`_snapshot_unchanged`
  的“existing 未传入时从存储补读旧快照”分支保留在调用方；
  `_materialize_authority` 的物化编排（联邦抓取、逐条 save、
  prune_stale、源状态记录）不动。
- `tests/test_ott_sdk_snapshot_materialize.py` 新增纯函数测试
  （不引服务层，不做磁盘 IO 与网络）：指纹忽略装饰字段与
  tags 排序、charCount 回退、未变/缺指纹/内容变化/归属元数据
  变化判定、captured_at 推进四段（含调用方误传旧指纹时原实现
  走第二段保留旧值的顺序口径）。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 指纹不含归属元数据字段：归属变化由 `snapshot_unchanged`
  的字段比对段单独捕获，两段分工不变。
- `next_captured_at` 的判定顺序：先 `snapshot_unchanged`，
  再比旧指纹与传入指纹——内容变化但调用方误传旧指纹时原实现
  走第二段保留旧值；调用方（`_materialize_authority`）始终传
  新条目标指纹，正常路径不受此顺序影响。
- `existing` 为 None 时服务层补读分支保留在调用方：SDK 版
  `snapshot_unchanged(entry, None)` 直接判已变，不做存储读。
- `captured_at` 非数值时 `float()` 行为与原实现一致（不另做
  容错），调用方传入的旧快照均为本层写盘产物。

## 不做

- 联邦物化、快照读写、prune、源状态记录未动。
- 刷新策略解析（用户覆盖 > 推断）与调度到期判定（`_is_due`，
  含 static 复查间隔与上次失败口径）未动，留待后续批次。
- `RefreshPolicy` 对象本身未动：ott_sdk 只消费条目 dict 与
  调用方算好的指纹/时间戳。
