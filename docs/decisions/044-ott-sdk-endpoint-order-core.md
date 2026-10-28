# ADR-044: OTT SDK 抽取第二十三批——联邦 endpoint 排序与 profile 声明纯核心（Phase 3b-part23）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-043 收尾时仍留给后续批次的归属评估（联邦装饰段与
解释器执行层残段）尚未终结，但复查
`ott_federation_provider.py` 发现 `_InstanceClient` 里一块更
小、更干净的纯计算段先行可抽：endpoint 的 priority 排序、
profile 声明映射与健康度排序。它只做 list/dict/字符串运算——
不碰 httpx 请求、缓存读写、线程锁与失败计数累积；与
federation（ADR-036）“纯核心只算、状态与执行由调用方留”
的模式一致。ADR-036 曾把“endpoint priority 排序、健康度
failover”整体记在调用方，本批把其中可纯化的排序计算
部分抽出，失败计数的状态维护仍留调用方，ADR-036 的表述
随之收窄。

## 决策

- `ott_sdk/federation.py` 新增（判定逻辑、容错口径与返回形状零改动）：
  - `sort_endpoints_by_priority(endpoints)`：按 priority 升序
    返回新列表，缺省 priority 为 1；不改动入参顺序。
  - `normalize_endpoint_profile(profile)`：仅 `"service"` /
    `"static"` 原样保留，其余（含缺省、非法值、非 str）归 None。
  - `endpoint_profiles(endpoints)`：url → profile 声明映射，
    空 url 跳过、同 url 只取首次出现（调用方传入的已是
    priority 排序后的列表，故首现即最高 priority 的声明）。
  - `order_endpoint_urls(endpoints, failure_counts)`：按
    （失败次数，priority）排序的 url 列表，未记录失败按
    0 次计，空 url 跳过，重复 url 按原样保留。
- `integration/ott_federation_provider.py` 的 `_InstanceClient`
  改为薄转发：`__init__` 用 `sort_endpoints_by_priority` 与
  `endpoint_profiles` 构造 `_endpoints` / `_profiles`；
  `_ordered_urls` 在锁内取失败计数快照、锁外调
  `order_endpoint_urls`（与原实现相同的锁语义）；
  `_build_instance_client` 合并分支的 profile 三元式改用
  `normalize_endpoint_profile`（同 url 去重与追加顺序不变）。
- `tests/test_ott_sdk_federation.py` 新增 2 组纯函数测试
  （不引 integration、不做网络）：priority 排序与 profile
  首现/非法归 None、健康度 failover 排序与重复 url 保留。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- priority 缺省为 1；`sort_endpoints_by_priority` 返回新列表，
  调用方合并分支仍对自有列表原地排序（对象身份不变）。
- profile 首现胜出：`_InstanceClient` 构造时传入的已是
  priority 排序后的列表，因此首现即最高 priority 声明；
  合并分支中新 url 的 profile 直接写入（新 url 不在旧
  `_profiles` 中，语义与原三元式一致）。
- 健康度排序键为（失败次数，priority），稳定排序保留同键
  的原相对顺序；失败计数快照在锁内取，排序在锁外做。
- 失败计数的累积 / 清零（`_record_success` /
  `_record_failure`）仍在 `_InstanceClient` 内，不进 ott_sdk。

## 不做

- 网络、缓存与客户端构造未动：`_client_for`、各
  `list_entries` / `list_sources` / `get_entry` / `get_segment`
  的 failover 循环仍在 `_InstanceClient`。
- 联邦装饰段（`_decorate_entries` /
  `_decorate_with_repo_meta` / `_finalize`）与解释器执行层
  残段的归属评估仍留给后续批次；本批只完成 endpoint
  排序与 profile 声明的纯核心抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 12 项与 HEAD 基线同一集合（均在未动区域）。
- 定向测试：test_ott_sdk_federation 10 通过（含新 SDK 测试
  2 条）；联邦相关 6 文件 74 通过；cross_repo / client
  13 通过。
- 全量测试：1436 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part22 的 1434 增加
  2 条新测试。
