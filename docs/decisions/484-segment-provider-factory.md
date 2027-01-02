# ADR-484: 分片 Provider 类兜底下沉到 Port 工厂

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`TextAdapter` 与 `TextSessionUseCase` 的分片 Provider 类兜底下沉——新端口 `ports/segment_provider_factory.py` + 新实现 `integration/segment_provider_factory.py` + `TextAdapter` / `TextSessionUseCase` 改持工厂 + `container.py` 装配改线 + 新测试 `tests/test_adr484_segment_provider_factory.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-483（`OttSegmentProvider` 工厂下沉；明确把 `TextAdapter` 持有的 `FileSegmentProvider` / `InMemorySegmentProvider` 定性为“Adapter 层的既有形态，不在 Bridge 规则范围内”而留在此轮之外）。本轮就是那个后续批次。

## 背景

ADR-483 收口时，Bridge 已零 Integration 直引，但 ARCHITECTURE.md
依赖规则表里还有两条未被落实的禁令：

- `Presentation -> Integration / Infrastructure` ❌
- `Application -> Domain / Ports / Config`（Integration 不在允许之列）

全仓 `grep` 确认违反这两条的最后一批**运行期**直引（`TYPE_CHECKING`
仅类型期导入不计）：

1. `presentation/adapters/text_adapter.py:333`——`buildFileTextSession`
   在 `_file_segment_provider_cls` 为 `None` 时懒加载
   `integration.file_segment_provider.FileSegmentProvider` 兜底。
2. `application/usecases/text_session_usecase.py:150`——`_shuffle_full`
   在 `_in_memory_provider_cls` 为 `None` 时懒加载
   `integration.in_memory_segment_provider.InMemorySegmentProvider` 兜底。

两处与 ADR-483 的 Bridge 情形同形：注入类 + 懒加载默认实现。
本轮用 ADR-483 同款工厂模式一并收口。

## 实测发现：改前先确认直持的范围

- `FileSegmentProvider` 生产侧只在 `text_adapter.py:333` 一处构造
  （其余出现点均为测试直接构造）；`InMemorySegmentProvider` 生产侧
  只在 `text_session_usecase.py:150` 一处构造（其余为测试直接构造）。
  注入点只有 `container.py:446-447`（`create_adapters` 内
  `TextAdapter` 装配），测试仓三处锁类注入（`test_text_adapter.py`
  两处、`test_text_session_usecase.py` 一处跟踪类）。
- 改前行为基线：有注入类时按类实例化；无注入时懒加载默认实现。
  `buildFileTextSession` 返回 `None` 是既有失败路径（调用方
  `startFileTextSession` 返回 `None`；Bridge 的 `build_session` 里
  `built is None` 即返回 `"failed"`），故“无工厂返回 `None`”无需新造
  失败通道，与 ADR-483 的 Bridge 处理一致。
- `_shuffle_full` 无工厂时的降级需要单独定：乱序是已建会话上的变换，
  没有既有的“乱序失败”信号通道；生产装配恒注入，此分支只出现在直接
  构造时。本轮定为**返回未乱序的自身**（会话本身仍可用），而非抛错
  （抛错会把一次缺注入变成整次载文失败，代价不对称）；测试锁死该行为。
- 索引缓存预热的归属：`buildFileTextSession` 原序列是
  `load_index_cache()` → `get_total_chars()` → 若 `_index` 非空且
  `_text` 为空则 `save_index_cache()`。`save` 只在缓存命中（`_index`
  非空）且无正文（大文件）时回写同一份索引；小文件 `_index` 恒空不触发。
  预热读写的是 provider 自身的磁盘索引缓存，属 Integration 关注点，
  且原序列直接碰 `provider._index` / `provider._text` 两个私有属性——
  随工厂下沉一并移入实现内，Adapter 不再碰私有状态。`save` 的触发条件
  与 `load` 的返回值语义原样保留（`load` 成功时 `_total_chars` 已由缓存
  设定，`save` 在 `get_total_chars()` 之前调用行为不变）。

## 决定

1. **新端口 `ports/segment_provider_factory.py`**：Protocol
   `SegmentProviderFactory`（`create_file(file_path, *,
   small_file_threshold=100_000) -> TextSegmentProvider`，
   `create_in_memory(text) -> TextSegmentProvider`）。实现类
   `integration.segment_provider_factory.SegmentProviderFactory`
   每次 `create` 新建一个 provider；无状态，由 container 装配一次复用。
   端口与实现同名、不同模块（ADR-482/483 同款有意为之的结构化类型同名），
   各导入点均显式写模块，本 ADR 注明以防误读。
2. **预热移入工厂实现**：`create_file` 内建 `FileSegmentProvider` 后
   执行原序列（`load_index_cache()`，命中且无正文时 `save_index_cache()`），
   再返回 provider；Adapter 只调 `factory.create_file(...)` 后取
   `get_total_chars()`。实现类 `FileSegmentProvider` /
   `InMemorySegmentProvider` 一字未改。
3. **TextAdapter 改持工厂**：构造参数由 `file_segment_provider_cls` /
   `in_memory_provider_cls` 改为 `segment_provider_factory`（`container.py`
   的 `create_adapters` 改为装配 `SegmentProviderFactory()` 实例）；
   `buildFileTextSession` 未注入工厂时返回 `None`——**懒加载兜底删除**；
   `buildProviderTextSession` 把工厂透传进新建的 `TextSessionUseCase`。
4. **TextSessionUseCase 改持工厂**：构造参数由 `in_memory_provider_cls`
   改为 `segment_provider_factory`；`_shuffle_full` 只调
   `factory.create_in_memory(shuffled)`，未注入时返回未乱序的自身；
   `_shuffle_full` / `_shuffle_feistel` 新建会话时把工厂透传下去。
5. **不改 QML**：`startFileTextSession` / `buildFileTextSession` /
   `buildProviderTextSession` 的签名与行为不变（生产装配恒注入工厂）；
   分段拼接 / 索引缓存 / 乱序语义原样保留。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ports/segment_provider_factory.py`（新） | Protocol `SegmentProviderFactory`（`create_file` / `create_in_memory`） |
| `src/backend/integration/segment_provider_factory.py`（新） | `SegmentProviderFactory`：`create_file`（含索引缓存预热）/ `create_in_memory` |
| `src/backend/presentation/adapters/text_adapter.py` | TYPE_CHECKING 导入改 Port；构造参数改 `segment_provider_factory`；`buildFileTextSession` 改调工厂、删懒加载兜底与预热序列；`buildProviderTextSession` 透传工厂 |
| `src/backend/application/usecases/text_session_usecase.py` | TYPE_CHECKING 导入改 Port；构造参数改 `segment_provider_factory`；`_shuffle_full` 改调工厂、无工厂返回自身；两处新建会话透传工厂 |
| `src/backend/config/container.py` | `create_adapters` 内 `FileSegmentProvider` / `InMemorySegmentProvider` 导入删除，改为装配 `SegmentProviderFactory()` 实例 |
| `tests/test_adr484_segment_provider_factory.py`（新） | 8 则：真实工厂文件/内存创建可用性、索引缓存预热、每次新建实例、Adapter 委托/无工厂返回 None、两则静态契约 |
| `tests/test_text_adapter.py` | 两则注入测试改工厂形态；懒加载兜底测试改为无工厂返回 None |
| `tests/test_text_session_usecase.py` | `_make_usecase` 注入真实工厂；跟踪类测试改跟踪工厂形态；新增无工厂返回自身测试 |
| `tests/test_container_adapters.py` | `Adapters` 携工厂实例断言 |
| `docs/decisions/484-segment-provider-factory.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 484 行） |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-484 收口 |

## 验证

- 目标测试：`tests/test_adr484_segment_provider_factory.py` +
  `tests/test_text_adapter.py` + `tests/test_text_session_usecase.py` +
  `tests/test_container_adapters.py` +
  `tests/test_adr483_ott_segment_provider_factory.py` **51 passed**
  （其中本轮新增 8 则、改写 5 则；静态契约在改前 HEAD 上必红：
  旧 `text_adapter.py` 含 `from ...integration...` 懒加载与
  `file_segment_provider_cls`，旧 `text_session_usecase.py` 含
  `from ...integration...` 懒加载与 `in_memory_provider_cls`）；
  另 `tests/test_backend.py` **58 passed**（含首轮全量发现的 1 则失败的修复，
  见下“基线比对”）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（484 行，0 行差异；编号 001–484 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr484.txt`）：**6641 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，424.56s；上轮 6632/0，+9 恰为本轮新增测试——ADR-484 文件 8 则 + 无工厂返回自身 1 则；首轮全量曾报 1 失败 `test_local_file_session_ignores_superseded_worker_result`，系该测试所用共享 mock adapter 未注入工厂、改后 `buildFileTextSession` 返回 None 所致，已在 `tests/test_backend.py::_create_mock_services` 按生产装配注入真实工厂修复，复跑后全绿）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只改工厂下沉、加测试与文档，产品 QML 一字未动），无截图。

## 已知局限与遗留

- ADR-483 的已知遗留至此全部收口（TextAdapter / TextSessionUseCase 不再直引任何 Integration 实现类——两文件内已无 `integration` 导入；`open_library_view_state_store` 是 ViewState 存储，属 Presentation 层自有状态，不在此列）。
- 新遗留（下一轮候选）：`application/services/snapshot_catalog_service.py` 仍在运行期直引 Integration（`EntrySnapshotStore` / `SourceStatusStore` 实例 + `refresh_policy` 助手，`OttFederationProvider` 仅 TYPE_CHECKING）——服务层直引，改动面比本轮大（需先给存储与刷新策略立 Port），留待后续轮次单独处理，不属本轮范围。
- `TYPE_CHECKING` 期导入不计入直引：`ai_text_adapter.py`（`LlmTextProvider` / `SecureTokenStore`）、`registry_adapter.py`（`OttCachedFetcher` / `OttFederationProvider` / `RepoManifestCache`）、`generate_ai_text_usecase.py`（`LlmTextProvider`）仅作类型标注，无运行期依赖，不属遗留。
- 端口 Protocol 与 integration 实现类同名（`SegmentProviderFactory`），属有意为之的结构化类型同名；若将来重命名实现类，须同步本 ADR 的说明，不改行为。
- 方向提问（2026-11-25）用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 推送导出需刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- CI 实际跑起来才能证明 ADR-481 的触发生效：推送后第一次 push 到远端 `dev/overhaul` 时复核 CI 日志（ADR-481 遗留，仍待推送）。

## ARCHITECTURE.md 同步

- 依赖规则表“Presentation -> Integration / Infrastructure ❌”与
  “Application -> Domain / Ports / Config”两行已是现行规则，本轮是该规则
  在分片 Provider 上的最后一次落实（此后 Presentation 与 Application
  再无运行期 Integration 直引，`container.py` 组合根与
  `snapshot_catalog_service.py` 服务层直引除外，见“已知局限”），不改表。
- 目录树只列到 `ports/` 与 `application/usecases/` 两级目录（ADR-020 同款：
  新增文件不逐项进树），两级目录均已在树内，无需改动；未新增/删除
  `src/backend/` 目录，未改其他函数归属；其余章节不动。
