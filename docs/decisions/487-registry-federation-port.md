# ADR-487: RegistryAdapter 的联邦依赖下沉到 Port

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`RegistryAdapter` 的联邦依赖下沉——新端口 `ports/registry_federation_provider.py`（协议 `RegistryFederationProvider`，适配器实际使用的 5 个方法 + 最近一次物化统计 2 只读属性）+ 适配器构造参数改持 Port 协议 + 无 catalog 兜底分支改读公开属性 + 新测试 `tests/test_adr487_registry_federation_port.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-486（快照目录服务的联邦依赖下沉；明确把 `RegistryAdapter`（Presentation）仍直接持有 `OttFederationProvider` 实现类定性为“已知遗留，Presentation 层联邦 Port 化涉及 Worker 与缓存装配，留待后续轮次单独处理”。本轮就是那个后续批次。遗留链至此收口：478→479→480→481→482→483→484→485→486→487）。

## 背景

ADR-486 收口时，Presentation 与 Application 层只剩两处联邦直引：

- `presentation/adapters/registry_adapter.py:34`——`TYPE_CHECKING`
  导入 `integration.ott_federation_provider.OttFederationProvider`
  （构造参数类型）；
- 同文件 `:1003-1004`——无 catalog 兜底分支直读实现类私有属性
  `self._federation._last_list_ok` / `self._federation._last_list_failed`
  （`refreshAllSources` 上报刷新统计用）。

类型期导入不计运行期直引，但适配器构造仍以 Integration 具体类做类型，
违反 ARCHITECTURE.md 依赖规则（Presentation 禁止依赖 Integration），
而私有属性直读则是运行期直引本身。本轮用 ADR-482/483/484/485/486
同款 Port 模式收口。

## 实测发现：改前先确认直持的范围

- 适配器对联邦类的使用面（即 Port 的方法集），全仓 `grep
  self._federation\.` 确认共 5 个方法 + 2 个私有属性：
  - `preview_manifest(url)`——`previewRepoManifest`（Worker 内预览订阅）。
  - `list_repos()`——`refreshRepo` / `refreshRepos`（Worker 内加载订阅列表）。
  - `list_all_entries()`——无 catalog 兜底：`loadFederatedEntries` 同步
    显示、`_revalidate_entries` 后台刷新、`refreshAllSources` /
    `refreshRepoEntries` 兜底分支。
  - `refresh_source(authority)`——无 catalog 兜底：`refreshSourceEntries`。
  - `repo_id_of_url(url)`——`removeRepo`（删除订阅前定位快照归属）。
  - `_last_list_ok` / `_last_list_failed`——仅 `refreshAllSources` 无
    catalog 兜底分支（`_refresh` 返回的 `ok` / `failed` 统计）。
- 与 ADR-486 服务协议的方法集**无交集**：服务用 `list_authorities` /
  `taken_down_authorities` / `authority_repo_urls` / `materialize` /
  `get_entry` / `authorities_of_repo`，适配器用上述 5 方法——两个视角
  各需一个窄协议，不宜合并成一个大协议（ADR-482/483/484/485/486
  同款“方法集 = 消费者实际使用的成员”口径）。
- Worker  entanglement 不影响 Port 化：联邦调用全部发生在 Worker
  任务闭包内（`BaseWorker(task=lambda: self._federation.…)`），改持
  协议只改构造参数类型与调用点类型，Worker 装配、信号连接、超时
  定时器、序号守卫一字未动。
- 生产装配恒注 catalog：`container.py` 的 `RegistryAdapter(...)`
  始终传 `catalog=snapshot_service`；无 catalog 兜底分支只在测试 /
  CLI 环境可达，但仍是生产代码路径，统计语义必须原样保留，不得
  以“生产走不到” 为由删分支或改语义。

## 决定

1. **新端口 `ports/registry_federation_provider.py`**：Protocol
   `RegistryFederationProvider`（5 方法 + 2 只读属性），方法签名与
   实现类逐字对齐。端口名与 ADR-486 的服务协议区分（同名会撞；
   `OttFederationProvider` 仍是服务视角协议，本端口是适配器视角），
   各导入点均显式写模块，本 ADR 注明以防误读。
2. **实现类补两个只读属性（对“实现类一字未改”惯例的有意例外）**：
   `_last_list_ok` / `_last_list_failed` 是私有属性、无公开访问器，
   Port 无法命名私有成员；不补访问器，兜底分支要么继续直读私有属性
   （Port 化落空），要么丢掉刷新统计（行为回归）。补
   `last_list_ok` / `last_list_failed` 两个 `@property`（各返回
   `list(...)` 副本，与适配器原 `list(self._federation._last_list_ok)`
   的取值口径一致），纯加法、行为中性、不改任何现有方法签名与
   调用点。除此之外实现类一字未改。
3. **适配器改持 Port**：`RegistryAdapter` 构造参数类型改为 Port
   协议（`TYPE_CHECKING` 自 ports 导入）；无 catalog 兜底分支改读
   公开属性（`list(self._federation.last_list_ok)` /
   `list(self._federation.last_list_failed)`，表达式形状不变）；
   调用点、Worker 装配、信号、超时与序号守卫一字未动。
   **不改 QML**：适配器 Slot 签名与行为不变；`container.py` 不改——
   配置层装配真实 integration 实现类本就是允许的，装配点原样保留。
4. **测试口径**：新测试复用 `test_registry_adapter.py` 的
   `DummyThreadPool`（捕获 worker、不真正执行，`worker.run()` 同步
   驱动，确定性）；假联邦只实现协议 5 方法 + 2 属性，另持
   `repos` / `entries` / `manifests` / `repo_map` / `failing`
   五个可配维度，覆盖订阅预览、列表加载、删除定位、三条无 catalog
   兜底路径、部分失败与全部失败两种统计上报。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ports/registry_federation_provider.py`（新） | Protocol `RegistryFederationProvider`（`preview_manifest` / `list_repos` / `list_all_entries` / `refresh_source` / `repo_id_of_url` + 只读属性 `last_list_ok` / `last_list_failed`） |
| `src/backend/integration/ott_federation_provider.py` | 补 `last_list_ok` / `last_list_failed` 两个只读 `@property`（返回副本）；其余一字未改 |
| `src/backend/presentation/adapters/registry_adapter.py` | 联邦类型改 `TYPE_CHECKING` 自 ports 导入；无 catalog 兜底分支改读公开属性；模块文档串补 ADR-487 注记 |
| `src/backend/ports/federation_provider.py` | 文档串遗留注记更新：适配器协议已于 ADR-487 落地 |
| `tests/test_adr487_registry_federation_port.py`（新） | 11 则：真实类结构满足协议、静态契约、订阅预览/列表/删除、无 catalog 兜底三路径、部分失败与全部失败统计、container 仍装配真实类 |
| `docs/decisions/487-registry-federation-port.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 487 行） |
| `docs/ARCHITECTURE.md` | 联邦行 + RegistryAdapter 行：补 ADR-487 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-487 收口 |

## 验证

- 目标测试：`tests/test_adr487_registry_federation_port.py` +
  `tests/test_registry_adapter.py` +
  `tests/test_registry_adapter_claims.py` +
  `tests/test_adr486_federation_provider_port.py` +
  `tests/test_ott_rule_federation.py` **84 passed**
  （其中本轮新增 11 则；静态契约在改前 HEAD 上必红：旧
  `registry_adapter.py` 含 `TYPE_CHECKING` 的
  `from ...integration.ott_federation_provider import` 与
  `_last_list_ok` / `_last_list_failed` 直读）；
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（487 行，0 行差异；编号 001–487 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr487.txt`）：**6669 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6658/0，+11 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- `RegistryAdapter` 仍以 `TYPE_CHECKING` 持有 `RepoManifestCache`
 （`refresh_manifest` / `clear_cache`）与 `OttCachedFetcher`
  （`fetch_json_with_cache`，注册表索引拉取）两个 Integration 类：
  manifest 缓存与注册表抓取的 Port 化是另一量级的工作（涉缓存
  装配与 TTL 策略），留待后续轮次单独处理；本轮只收口联邦直引。
- `AiTextAdapter` / `generate_ai_text_usecase` 的 `TYPE_CHECKING`
  integration 导入（`LlmTextProvider` / `SecureTokenStore`）同理，
  属 LLM 依赖、非联邦依赖，留待后续轮次单独处理。
- 至此 Presentation 与 Application 层再无联邦实现类直引：联邦
  直引只剩 `container.py` 的配置层装配（允许）与实现类自身；
  遗留链收口：478→479→480→481→482→483→484→485→486→487。
- `last_list_ok` / `last_list_failed` 属性返回副本：调用方拿到
  的是快照，之后 `refresh_source` / `list_all_entries` 的再次
  调用不会改写已取到的列表；与适配器原 `list(...)` 取值口径一致。
