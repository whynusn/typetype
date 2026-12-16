# ADR-488: RegistryAdapter 的 manifest 缓存与注册表抓取依赖下沉到 Port

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`RegistryAdapter` 的 manifest 缓存与注册表抓取依赖下沉——新端口 `ports/repo_manifest_cache.py`（协议 `RepoManifestCache`，适配器实际使用的 2 个方法）+ `ports/registry_fetcher.py`（协议 `RegistryFetcher`，适配器实际使用的 1 个方法）+ 适配器构造参数改持 Port 协议 + 新测试 `tests/test_adr488_registry_adapter_ports.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-487（RegistryAdapter 的联邦依赖下沉；明确把 `RepoManifestCache` / `OttCachedFetcher` 的 `TYPE_CHECKING` 导入定性为“已知遗留，manifest 缓存与注册表抓取的 Port 化是另一量级的工作，留待后续轮次单独处理”。本轮就是那个后续批次。遗留链至此收口：478→479→480→481→482→483→484→485→486→487→488）。

## 背景

ADR-487 收口时，Presentation 与 Application 层只剩三处 Integration 类型期导入：

- `registry_adapter.py:34-35`——`TYPE_CHECKING`
  导入 `integration.ott_cached_fetcher.OttCachedFetcher` /
  `integration.ott_repo_manifest.RepoManifestCache`
  （构造参数类型）；
- `ai_text_adapter.py:16-17` /
  `generate_ai_text_usecase.py:9`——LLM 依赖（`LlmTextProvider` /
  `SecureTokenStore`），非本轮范围。

类型期导入不计运行期直引，但适配器构造仍以 Integration 具体类做类型，
违反 ARCHITECTURE.md 依赖规则（Presentation 禁止依赖 Integration）。
本轮用 ADR-482/483/484/485/486/487 同款 Port 模式收口前两项。

## 实测发现：改前先确认直持的范围

- 适配器对 manifest 缓存的使用面，全仓 `grep
  self._manifest_cache\.` 确认共 2 个方法：
  - `clear_cache(url, pinned_ref=...)`——`removeRepo`（删除订阅时清
    缓存，钉扎槽一并清除）。
  - `refresh_manifest(repo)`——`refreshRepo`（强制刷新单条订阅的
    manifest，Worker 内）。
  - `get_manifest` / `load_local_manifest` 是联邦内部的拉取路径，
    不在适配器路径上，不进协议。
- 适配器对抓取类的使用面，全仓 `grep
  self._registry_fetcher\.` 确认共 1 个方法：
  - `fetch_json_with_cache(...)`——`refreshRegistryIndex` 的 `_load`
    闭包（发现页注册表索引拉取；cache_key 固定 `"registry-index"`，
    max_bytes=MAX_REGISTRY_BYTES，force 透传）。
  - `fetch_text_with_cache` / `read_cache` / `write_cache` 是联邦与
    脚本客户端的路径，不在适配器路径上，不进协议。
- 与 ADR-487 的联邦协议无交集：两个新协议各覆盖一个窄使用面，
  不宜合并成一个大协议（ADR-482/483/484/485/486/487 同款“方法集 =
  消费者实际使用的成员”口径）。
- Worker 纠缠不影响 Port 化：两处调用全部发生在 Worker
  任务闭包内（`BaseWorker(task=...)`），改持协议只改构造参数类型，
  Worker 装配、信号连接、超时定时器、序号守卫一字未动。
- 实现类一字未改：两个协议的方法签名与实现类逐字对齐（测试以
  `inspect.signature` 参数名/缺省值/kind 逐项比对），无需像
  ADR-487 那样补公开属性——两处调用只用公开方法，无私有属性直读。
- 生产装配恒注真实类：`container.py` 的 `RegistryAdapter(...)`
  始终传 `manifest_cache=providers.manifest_cache` 与
  `registry_fetcher=_build_registry_index_fetcher(...)`；配置层装配
  真实 integration 实现类本就是允许的，装配点原样保留。

## 决定

1. **新端口 `ports/repo_manifest_cache.py`**：Protocol
   `RepoManifestCache`（`clear_cache` / `refresh_manifest`），与
   实现类同名、不同模块（ADR-482/485 同款命名惯例；结构化类型，
   不必继承协议）。`refresh_manifest` 的 `repo` 参数类型为
   `SourceRepoEntry`（`TYPE_CHECKING` 自 `config.runtime_config`
   导入）。
2. **新端口 `ports/registry_fetcher.py`**：Protocol
   `RegistryFetcher`（`fetch_json_with_cache` 一个方法，签名与实现类
   逐字对齐，含 `mirror_url` / `ipfs_cid` 可选参数）。协议名取消费
   者视角（ADR-487 的 `RegistryFederationProvider` 同款），与实现
   类 `OttCachedFetcher` 区分：本端口只覆盖“注册表索引抓取”这一个
   使用面。
3. **适配器改持 Port**：`RegistryAdapter` 构造参数类型改为两个
   Port 协议（`TYPE_CHECKING` 自 ports 导入）；调用点、Worker
   装配、信号、超时与序号守卫一字未动。**不改 QML**：适配器 Slot
   签名与行为不变；`container.py` 不改。
4. **测试口径**：新测试复用 `test_registry_adapter.py` 的
   `DummyThreadPool`（捕获 worker、不真正执行，`worker.run()` 同步
   驱动，确定性）；假缓存只实现协议 2 方法，假抓取只实现协议 1
   方法，覆盖订阅删除清理（钉扎/非钉扎）、单订阅强制刷新、注册表
   索引拉取失败与成功两路、force 透传。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ports/repo_manifest_cache.py`（新） | Protocol `RepoManifestCache`（`clear_cache` / `refresh_manifest`） |
| `src/backend/ports/registry_fetcher.py`（新） | Protocol `RegistryFetcher`（`fetch_json_with_cache`） |
| `src/backend/presentation/adapters/registry_adapter.py` | 联邦/缓存/抓取三类依赖的类型改 `TYPE_CHECKING` 自 ports 导入；模块文档串与两处注释补 ADR-488 注记 |
| `tests/test_adr488_registry_adapter_ports.py`（新） | 9 则：真实类结构满足协议（含签名逐项比对）、静态契约、删除清理×2、单订阅强制刷新、索引拉取失败/成功、container 仍装配真实类 |
| `docs/decisions/488-registry-adapter-manifest-cache-ports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 488 行） |
| `docs/ARCHITECTURE.md` | RepoManifestCache 行 + RegistryAdapter 行：补 ADR-488 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-488 收口 |

## 验证

- 目标测试：`tests/test_adr488_registry_adapter_ports.py` +
  `tests/test_registry_adapter.py` +
  `tests/test_registry_adapter_claims.py` +
  `tests/test_adr487_registry_federation_port.py` +
  `tests/test_ott_rule_federation.py` **84 passed**
  （其中本轮新增 9 则；静态契约在改前 HEAD 上必红：旧
  `registry_adapter.py` 含两行 `TYPE_CHECKING` 的 integration
  导入与 `OttCachedFetcher` 构造参数类型）；
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（488 行，0 行差异；编号 001–488 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr488.txt`）：**6678 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6669/0，+9 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- `AiTextAdapter` / `generate_ai_text_usecase` 的 `TYPE_CHECKING`
  integration 导入（`LlmTextProvider` / `SecureTokenStore`）仍在：
  属 LLM 依赖、非 manifest/缓存/抓取依赖，留待后续轮次单独处理；
  至此 Presentation 与 Application 层再无 manifest/缓存/抓取/
  联邦实现类直引。
- `RepoManifestCache.get_manifest` / `load_local_manifest` 与
  `OttCachedFetcher.fetch_text_with_cache` / `read_cache` /
  `write_cache` 不在两个新协议内：它们是联邦/脚本客户端内部路径，
  仍由 integration 类自身提供；若后续有 Presentation/Application
  消费方再扩协议。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488。
