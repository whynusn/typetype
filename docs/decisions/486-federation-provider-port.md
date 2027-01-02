# ADR-486: 快照目录服务的联邦依赖下沉到 Port

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`SnapshotCatalogService` 的联邦依赖下沉——新端口 `ports/federation_provider.py`（协议 `OttFederationProvider`，服务实际使用的 6 个成员）+ 服务构造参数改持 Port 协议 + 新测试 `tests/test_adr486_federation_provider_port.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-485（快照目录服务存储与刷新策略下沉；明确把 `OttFederationProvider` 仍以 `TYPE_CHECKING` 导入留在服务内定性为“已知遗留，联邦 Port 化方法面大、涉及 Worker 与缓存装配，留待后续轮次单独处理”。本轮就是那个后续批次，遗留链至此收口：478→479→480→481→482→483→484→485→486）。

## 背景

ADR-485 收口时，全仓 `grep` 确认违反 ARCHITECTURE.md 依赖规则的
最后一处 Application 层直引是：

- `application/services/snapshot_catalog_service.py:45`——`TYPE_CHECKING`
  导入 `integration.ott_federation_provider.OttFederationProvider`
  （构造参数类型）。

类型期导入不计运行期直引，但服务构造仍以 Integration 具体类做类型，
违反 `Application -> Domain / Ports / Config`（Integration
不在允许之列）。本轮用 ADR-482/483/484/485 同款 Port 模式收口。

## 实测发现：改前先确认直持的范围

- 服务对联邦类的使用面（即 Port 的方法集），全仓 `grep
  self._federation\.` 确认共 6 个成员：
  - `list_authorities()`——`refresh_and_list_all` 列全部源、
    `_materialize_authority` 失败文案分支。
  - `taken_down_authorities()`——`_taken_down_authorities`（经
    `getattr` 防御调用）与 `_purge_dropped_sources`（taken-down
    不算掉线，快照保留备审计）。
  - `authority_repo_urls()`——`_purge_dropped_sources`（掉线判定
    的存活 url 集）与 `refresh_repo_url`（按 url 选 authority）。
  - `materialize(authority)`——`_materialize_authority`（物化单源
    并落盘；返回 `None` 记失败、保留旧快照）。
  - `get_entry(authority, entry_id)`——`load_entry` 快照无正文时兜底。
  - `authorities_of_repo(repo_id)`——`refresh_repo`（订阅级刷新）
    与 `remove_repo`（删除订阅清理）。
- `RegistryAdapter` 用的 `preview_manifest` / `list_repos` /
  `list_all_entries` / `refresh_source` / `repo_id_of_url` 与私有
  `_last_list_ok` / `_last_list_failed` 不在服务路径上，不进本协议
  （见下“已知局限”）。
- 改前行为基线：服务构造即持有联邦实例；`_taken_down_authorities`
  对未实现该方法的旧替身返回空集（不过滤），该防御语义与 Port 化
  无关，原样保留。

## 决定

1. **新端口 `ports/federation_provider.py`**：Protocol
   `OttFederationProvider`（6 方法），方法签名与实现类逐字对齐（含
   `materialize` 返回 `list[dict] | None`——`None` 表示源不可用，
   区别于“成功但 0 条”——与 `get_entry` 的 `dict | None`）。端口与
   实现同名、不同模块（ADR-482/483/484/485 同款有意为之的结构化类型
   同名），各导入点均显式写模块，本 ADR 注明以防误读。
2. **服务改持 Port**：`SnapshotCatalogService` 构造参数类型改为 Port
   协议（`TYPE_CHECKING` 自 ports 导入）；构造参数名、调用点、
   `_taken_down_authorities` 的 `getattr` 防御、`status_store` 为
   `None` 的短路语义一字未动。运行期导入仍只剩 ott_sdk。
   **不改 QML**：服务方法签名与行为不变；`container.py` 不改——
   配置层装配真实 integration 实现类本就是允许的，装配点原样保留。
3. **实现类一字未改**：`OttFederationProvider` 无任何改动；测试替身
   与生产行为均不依赖具体类。
4. **测试口径**：新测试复用 ADR-485 的 `_FakeSnapshotStore` /
   `_FakeStatusStore` / `_entry`（跨测试文件导入，本仓已有
   `tests.sync_thread_pool` 同款先例）；假联邦只实现协议 6 方法，
   另持 `repo_map` / `taken_down` / `details` 三个可配维度，覆盖
   订阅级刷新、按 url 刷新、删除清理、taken-down 隐藏保留、
   `get_entry` 兜底全路径。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ports/federation_provider.py`（新） | Protocol `OttFederationProvider`（`list_authorities` / `taken_down_authorities` / `authority_repo_urls` / `materialize` / `get_entry` / `authorities_of_repo`） |
| `src/backend/application/services/snapshot_catalog_service.py` | 联邦类型改 `TYPE_CHECKING` 自 ports 导入；模块文档串补 ADR-486 注记 |
| `tests/test_adr486_federation_provider_port.py`（新） | 9 则：真实类结构满足协议、内存假联邦驱动刷新/载入/`get_entry` 兜底、taken-down 隐藏保留、订阅级刷新、按 url 刷新、删除清理、静态契约、container 仍装配真实类 |
| `docs/decisions/486-federation-provider-port.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 486 行） |
| `docs/ARCHITECTURE.md` | 快照目录小节与函数归属表：服务行补联邦 Port 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-486 收口 |

## 验证

- 目标测试：`tests/test_adr486_federation_provider_port.py` +
  `tests/test_adr485_snapshot_catalog_ports.py` +
  `tests/test_refresh_policy.py` +
  `tests/test_snapshot_catalog_service.py` +
  `tests/test_entry_snapshot_store.py` +
  `tests/test_source_status_store.py` +
  `tests/test_ott_rule_federation.py` **105 passed**
  （其中本轮新增 9 则；静态契约在改前 HEAD 上必红：旧
  `snapshot_catalog_service.py` 含 `TYPE_CHECKING` 的
  `from ...integration.ott_federation_provider import`）；
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（486 行，0 行差异；编号 001–486 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr486.txt`）：**6658 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6649/0，+9 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- `RegistryAdapter`（Presentation）仍直接持有 `OttFederationProvider`
  实现类（`preview_manifest` / `list_repos` / `list_all_entries` /
  `refresh_source` / `repo_id_of_url` + 私有 `_last_list_ok` /
  `_last_list_failed` 直读），`bridge.py` 的分片适配注释亦然；
  `AiTextAdapter` / `generate_ai_text_usecase` 的 `TYPE_CHECKING`
  integration 导入同理。Presentation 层联邦 Port 化涉及 Worker
  与缓存装配，是另一量级的工作，留待后续轮次单独处理；本轮只收口
  Application 层（服务）的联邦直引，遗留链至此收口：
  478→479→480→481→482→483→484→485→486。
- `_taken_down_authorities` 的 `getattr` 防御调用保留：协议已把该
  方法列为必需，防御只为兼容未实现它的旧替身；新替身均实现该方法。
