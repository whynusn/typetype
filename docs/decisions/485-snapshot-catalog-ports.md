# ADR-485: 快照目录服务存储与刷新策略下沉到 Port + ott_sdk

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`SnapshotCatalogService` 的存储与刷新策略直引下沉——`refresh_policy` 规范位置迁至 `ott_sdk/refresh_policy.py`（旧模块留兼容 re-export 薄垫片）+ 新端口 `ports/entry_snapshot_store.py` / `ports/source_status_store.py` + 服务改持 Port + 新测试 `tests/test_adr485_snapshot_catalog_ports.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-484（分片 Provider 类兜底下沉；明确把 `snapshot_catalog_service.py` 的服务层直引定性为“已知遗留，留待后续轮次单独处理”。本轮就是那个后续批次，遗留链至此收口：478→479→480→481→482→483→484→485）。

## 背景

ADR-484 收口时，全仓 `grep` 确认违反 ARCHITECTURE.md 依赖规则的
最后一批**运行期**直引（`TYPE_CHECKING` 仅类型期导入不计）：

- `application/services/snapshot_catalog_service.py:22`——运行期导入
  `integration.entry_snapshot_store.EntrySnapshotStore`（构造参数类型）。
- `application/services/snapshot_catalog_service.py:23-27`——运行期导入
  `integration.refresh_policy`（`RefreshPolicy` / `infer_policy` /
  `source_type_of`，`_policy_for` 与 `_materialize_authority` /
  `_record_source_ok` 运行期调用）。
- `application/services/snapshot_catalog_service.py:28`——运行期导入
  `integration.source_status_store.SourceStatusStore`（构造参数类型）。

三处同形：服务层直接持有 Integration 存储类 + 直接调用 Integration
纯函数，违反 `Application -> Domain / Ports / Config`（Integration
不在允许之列）。本轮用 ADR-482/483/484 同款 Port 模式一并收口；
刷新策略本身是纯数据类 + 纯函数（无 I/O、无 Qt、无网络），按
Phase 3b 既定轨迹迁入 ott_sdk 纯核心。

## 实测发现：改前先确认直持的范围

- 服务对两存储类的使用面（即 Port 的方法集）：
  - `EntrySnapshotStore`：`list_all()`、`get(authority, entry_id)`、
    `save(entry, captured_at, policy, fingerprint, last_checked_at)`、
    `prune_stale(authority, live_ids, max_per_source)`、
    `due_for_refresh(now)`、`clear_authority(authority)`——6 个方法，
    `list()` / `prune()` / `clear_cache()` 服务不用，不进协议。
  - `SourceStatusStore`：`list_all()`、`get(authority)`、
    `update(authority, *, state, message, checked_at, source_label,
    source_type, repo_id, repo_name, repo_url, refresh_policy)`、
    `remove(authority)`——4 个方法，全部为服务所用。
- `refresh_policy` 的引用面：运行期只有服务与 `EntrySnapshotStore.save`
  的 `policy: RefreshPolicy` 类型；测试侧 `test_refresh_policy.py` /
  `test_snapshot_catalog_service.py` / `test_entry_snapshot_store.py` /
  `test_ott_rule_federation.py` 从 integration 导入。`ott_sdk/snapshot.py`
  的策略口径注释与 `ott_federation_provider.py` 的
  `source_type_of` 注释仍写旧路径，随本轮一并改到 ott_sdk。
- 改前行为基线：服务构造即持有两个存储实例与策略函数；`status_store`
  为 `None` 时状态读写全部短路（`list_source_statuses` 返回 `{}`），
  该语义与 Port 化无关，原样保留。
- `OttFederationProvider` 仍以 `TYPE_CHECKING` 导入留在服务内（类型期，
  不计入运行期直引）：联邦 Port 化是另一量级的工作（provider 方法面
  大、涉及 Worker 与缓存装配），不在本轮范围，记为已知局限。

## 决定

1. **刷新策略迁入 ott_sdk**：`integration/refresh_policy.py` 原样移入
   `ott_sdk/refresh_policy.py`（内容一字未改，只在模块头注明规范位置
   与 ADR-485）；旧路径留兼容 re-export 薄垫片（转发同一对象，
   `MODE_*` / `RefreshPolicy` / `infer_policy` / `source_type_of`），
   旧调用方无需改动；`ott_sdk/__init__.py` 文档串补刷新策略条目；
   `EntrySnapshotStore.save` 的策略类型改从 ott_sdk 导入。
2. **新端口 `ports/entry_snapshot_store.py` / `ports/source_status_store.py`**：
   Protocol `EntrySnapshotStore`（6 方法）/ `SourceStatusStore`（4 方法），
   方法签名与实现类逐字对齐（含 `save` 的 `policy: RefreshPolicy`、
   `update` 的全部 keyword-only 参数与缺省值）。端口与实现同名、不同
   模块（ADR-482/483/484 同款有意为之的结构化类型同名），各导入点均显
   式写模块，本 ADR 注明以防误读。`save` 的策略类型自 `ott_sdk.refresh_policy`
   导入——ott_sdk 是无 Qt、无网络的纯核心（最内层），Port 依赖它与依赖
   Domain 同理，不违反分层。
3. **服务改持 Port**：`SnapshotCatalogService` 构造参数类型改为两个 Port
   协议（`TYPE_CHECKING` 导入，运行期导入只剩 ott_sdk）；策略函数改从
   `ott_sdk.refresh_policy` 运行期导入；构造参数名、调用点、`status_store`
   为 `None` 的短路语义、`_policy_for` 的覆盖 > 声明 > 推断顺序一字未动。
   **不改 QML**：服务方法签名与行为不变；`container.py` 不改——配置层
   装配真实 integration 实现类本就是允许的，装配点原样保留。
4. **实现类一字未改**：`EntrySnapshotStore` / `SourceStatusStore` 除
   `save` 的策略类型导入路径外无任何改动；`refresh_policy` 模块内容
   未改；测试替身与生产行为均不依赖具体类。
5. **测试导入口径**：`test_refresh_policy.py` 与
   `test_snapshot_catalog_service.py` 改从 ott_sdk 导入（规范位置）；
   `test_entry_snapshot_store.py` 与 `test_ott_rule_federation.py` 保留
   旧路径导入，顺带证明 shim 兼容。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ott_sdk/refresh_policy.py`（移入） | `integration/refresh_policy.py` 原样迁移；模块头注明规范位置与 ADR-485 |
| `src/backend/integration/refresh_policy.py`（新，薄垫片） | 兼容 re-export：转发 `MODE_*` / `RefreshPolicy` / `infer_policy` / `source_type_of`（同一对象） |
| `src/backend/ports/entry_snapshot_store.py`（新） | Protocol `EntrySnapshotStore`（`get` / `list_all` / `save` / `prune_stale` / `due_for_refresh` / `clear_authority`） |
| `src/backend/ports/source_status_store.py`（新） | Protocol `SourceStatusStore`（`get` / `list_all` / `update` / `remove`） |
| `src/backend/application/services/snapshot_catalog_service.py` | 运行期 integration 导入删除；策略改从 `ott_sdk.refresh_policy` 导入；两存储类型改 `TYPE_CHECKING` 自 ports 导入 |
| `src/backend/integration/entry_snapshot_store.py` | `RefreshPolicy` 导入改从 `..ott_sdk.refresh_policy` |
| `src/backend/integration/ott_federation_provider.py` | 注释 `refresh_policy.source_type_of` → `ott_sdk.refresh_policy.source_type_of` |
| `src/backend/ott_sdk/snapshot.py` | 策略口径注释 `integration/refresh_policy.RefreshPolicy` → `ott_sdk/refresh_policy.RefreshPolicy` |
| `src/backend/ott_sdk/__init__.py` | 文档串补刷新策略条目 |
| `tests/test_adr485_snapshot_catalog_ports.py`（新） | 8 则：规范位置 + shim 同一对象、真实类结构满足协议、内存假实现驱动刷新/载入/状态全路径、失败记状态、prune 清理、scheduled_tick 到期刷新、静态契约、container 仍装配真实类 |
| `tests/test_refresh_policy.py` / `tests/test_snapshot_catalog_service.py` | 策略导入改从 ott_sdk（规范位置） |
| `docs/decisions/485-snapshot-catalog-ports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 485 行） |
| `docs/ARCHITECTURE.md` | 快照目录小节与函数归属表：`RefreshPolicy` 位置改 ott_sdk，两存储行与服务行补 Port 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-485 收口 |

## 验证

- 目标测试：`tests/test_adr485_snapshot_catalog_ports.py` +
  `tests/test_refresh_policy.py` +
  `tests/test_snapshot_catalog_service.py` +
  `tests/test_entry_snapshot_store.py` +
  `tests/test_source_status_store.py` +
  `tests/test_ott_rule_federation.py` **96 passed**
  （其中本轮新增 8 则、改写 2 个文件导入；静态契约在改前 HEAD 上必红：
  旧 `snapshot_catalog_service.py` 含 3 处运行期 `from ...integration`
  导入；旧 `test_refresh_policy.py` 从 integration 导入）；
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（485 行，0 行差异；编号 001–485 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr485.txt`）：**6649 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6641/0，+8 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `OttFederationProvider` 仍以 `TYPE_CHECKING` 导入留在
  `snapshot_catalog_service.py`（类型期，不计运行期直引）：联邦 Port
  化方法面大、涉及 Worker 与缓存装配，留待后续轮次单独处理。
- `RegistryAdapter` / `AiTextAdapter` / `generate_ai_text_usecase` 的
  TYPE_CHECKING integration 导入同理（类型期，不计），不在本轮范围。
- `integration/refresh_policy.py` 薄垫片永久保留（旧测试与外部导入
  兼容），删除它不在本轮范围。
