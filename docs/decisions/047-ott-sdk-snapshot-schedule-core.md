# ADR-047: OTT SDK 抽取第二十六批——快照调度纯核心（Phase 3b-part26）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-045（快照存储写路径）与 ADR-046（快照物化判定）落地后，
`application/services/snapshot_catalog_service.py` 里仍剩最后一块
调度纯计算：后台 revalidate 的“何时该抓”判定（`_is_due`）与
上游已移除源的快照清理集判定（`_purge_dropped_sources`）。
前者只做模式分支、上次检查时间回退与数值比较——不碰联邦物化、
快照读写、状态存储读写与策略解析；后者只做 authority 集合差与
首条快照归属 url 比对——不碰删快照与删状态的执行。与
snapshot_materialize（ADR-046）“纯核心只算、状态与执行由调用方
留”的模式一致。本批把 ADR-046 表述中“调度到期判定仍在调用方”
收窄为“联邦物化、快照读写、prune、源状态记录、策略解析与静态
复查间隔的配置读取仍在调用方”，纯判定部分归 ott_sdk。

## 决策

- `ott_sdk/snapshot_schedule.py` 新增（判定逻辑与返回形状零改动）：
  - `is_catalog_due(snaps, status, policy_mode, policy_interval_seconds,
    static_recheck_seconds, now)`：无快照 → 到期；上次状态为
    failed → 到期（即使 on_demand 也重试，与原实现“失败重试优先
    于模式分支”的顺序一致）；on_demand → 不到期；interval →
    上次检查 + interval_seconds 到期；static → 上次检查 + 调用方
    传入的静态复查间隔（`ott.cache_ttl_seconds`）到期；未知模式 →
    不到期（调用方 `RefreshPolicy` 已归一化非法模式为 on_demand，
    本分支仅作防御，与原 else 分支一致）。上次检查时间口径与原
    实现逐行一致：状态存储 `last_checked_at` 为数值时取之，否则
    取全部快照 `last_checked_at` / `captured_at` 的最大值（缺失按
    0.0）；间隔钳制 `max(0, interval)`，到期条件为
    `checked + interval <= now`（恰到期即到期）。
  - `dropped_source_authorities(snapshots_by_authority,
    current_authorities, live_repo_urls)`：authority 非空、当前上游
    authority 集之外、且首条快照 `_repo_url`（去尾斜杠后）仍属于
    本次解析出的存活订阅 url 集时判定为掉线源；manifest 拉取失败
    导致某订阅本次一个源都没解析出时，其 url 不在存活集内，故不
    误删其快照（原实现“只在订阅确实解析出了其他源时判定”口径）。
    空快照组（调用方按 `list_all` 分组不可能出现）防御性跳过，
    不改变任何真实输入的结果。
- `application/services/snapshot_catalog_service.py` 改为薄壳：
  `_is_due` 只剩状态存储读与策略解析（无快照时仍在策略解析前
  短路返回 True，与原实现顺序一致，避免对空条目走策略解析）；
  `_purge_dropped_sources` 只剩删快照与删状态的执行；不再使用的
  `MODE_*` 导入随之删除。
- `tests/test_ott_sdk_snapshot_schedule.py` 新增纯函数测试
  （不引服务层，不做磁盘 IO 与网络）：无快照到期、失败重试优先
  于 on_demand、on_demand 不到期、interval 按状态检查时间与快照
  时间回退到期（含恰到期）、负间隔钳制、static 用静态复查间隔、
  未知模式不到期、掉线源仅当订阅仍存活时清理、manifest 失败时
  不误删。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新；`ott_sdk/snapshot_materialize.py` 的
  “不在本模块内”说明同步指向 `snapshot_schedule`。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `is_catalog_due` 的判定顺序：无快照 → 失败重试 → on_demand →
  interval/static；失败重试优先于模式分支是原实现语义（上次失败
  的 on_demand 随机源后台 revalidate 也会重试），不得“优化”为
  模式优先。
- 掉线源判定不以“订阅已删除”为条件，而以“订阅本次解析出了
  其他源”为条件：manifest 拉取失败时订阅下源集为空，不能据此
  误删该订阅全部快照。
- `next_refresh_at` 的计算（`RefreshPolicy` 对象）与静态复查间隔
  的配置读取仍在调用方：本模块只消费归一化后的模式/间隔数值，
  不引入配置层依赖，保持 ott_sdk 仅标准库。
