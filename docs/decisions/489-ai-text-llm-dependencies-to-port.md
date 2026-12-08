# ADR-489: AiTextAdapter / GenerateAiTextUseCase 的 LLM 依赖下沉到 Port

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`AiTextAdapter` / `GenerateAiTextUseCase` 的 LLM 依赖下沉——新端口 `ports/llm_text_provider.py`（协议 `LlmTextProvider`，两处消费方实际使用的 3 个成员）+ 适配器 token 存储改持既有 `ports/token_store.py` 的 `TokenStore` 协议 + 新测试 `tests/test_adr489_ai_text_llm_port.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-488（RegistryAdapter 的 manifest 缓存与注册表抓取依赖下沉；明确把 `AiTextAdapter` / `generate_ai_text_usecase` 的 `TYPE_CHECKING` integration 导入（`LlmTextProvider` / `SecureTokenStore`）定性为“已知遗留，属 LLM 依赖、非 manifest/缓存/抓取依赖，留待后续轮次单独处理”。本轮就是那个后续批次。遗留链至此收口：478→479→480→481→482→483→484→485→486→487→488→489）。

## 背景

ADR-488 收口时，Presentation 与 Application 层只剩三处 Integration 类型期导入，全部在 AI 智能推荐链上：

- `ai_text_adapter.py:16-17`——`TYPE_CHECKING`
  导入 `integration.llm_text_provider.LlmTextProvider` /
  `integration.secure_token_store.SecureTokenStore`
  （构造参数类型）；
- `generate_ai_text_usecase.py:9`——`TYPE_CHECKING`
  导入 `integration.llm_text_provider.LlmTextProvider`
  （构造参数类型）。

类型期导入不计运行期直引，但适配器与用例构造仍以 Integration 具体类做类型，
违反 ARCHITECTURE.md 依赖规则（Presentation 禁止依赖 Integration）。
本轮用 ADR-482/483/484/485/486/487/488 同款 Port 模式收口这三项。

## 实测发现：改前先确认直持的范围

- 用例对 LLM 的使用面，全仓 `grep self._llm\.` 确认共 2 个成员：
  - `generate_text_stream(weak_chars)`——`execute`（薄弱字 → 流式文本）。
  - `max_chars`——`execute`（`_trim_to_length` 的截断上限）。
  - `_stream_openai_chat` / `_stream_openai_response` / `_stream_anthropic` /
    `_build_prompt` / `_auth_headers` 是实现类内部的三路流式实现与辅助，
    不在用例路径上，不进协议。
- 适配器对 LLM 的使用面，全仓 `grep self._llm\.` 确认共 1 个方法：
  - `update_config(...)`——`updateBaseUrl` / `updateModel` /
    `updateApiFormat` / `updateMaxChars`（设置页改配置时同步 LLM 配置，
    四路各传一个关键字参数、其余留 None）。
- 适配器对 token 存储的使用面，全仓 `grep self._token_store\.` 确认共 2 个方法：
  - `get_token(AI_API_KEY)`——`has_api_key`。
  - `save_token(AI_API_KEY, api_key)`——`updateApiKey`。
  - `delete_token` 不在适配器路径上，但它已是既有 `TokenStore` 协议的
    成员，不为此立新协议（见下“决定”第 2 条）。
- token 存储不需新端口：`ports/token_store.py` 的 `TokenStore`
  协议（`get_token` / `save_token` / `delete_token`）早已存在，
  `SecureTokenStore` 显式实现它（`class SecureTokenStore(TokenStore)`），
  `wenlai_gateway` 已是同款用法——适配器直接改持该协议即可。
- 与 ADR-487/488 的协议无交集：LLM 协议覆盖流式生成 + 配置同步这一个
  窄使用面，不宜并入联邦/缓存/抓取协议（ADR-482/483/484/485/486/487/488
  同款“方法集 = 消费者实际使用的成员”口径）。
- 实现类一字未改：协议的方法签名与实现类逐字对齐（测试以
  `inspect.signature` 参数名/缺省值/kind 逐项比对），无需像
  ADR-487 那样补公开属性——三处调用只用公开方法与只读属性，无私有属性直读。
- 生产装配恒注真实类：`container.py` 的 `AiTextAdapter(...)`
  始终传 `llm_provider=providers.llm` 与
  `token_store=infra.token_store`；配置层装配真实 integration 实现类
  本就是允许的，装配点原样保留。

## 决定

1. **新端口 `ports/llm_text_provider.py`**：Protocol
   `LlmTextProvider`（`max_chars` 只读属性 / `update_config` /
   `generate_text_stream`），与实现类同名、不同模块（ADR-482/485/488
   同款命名惯例；结构化类型，不必继承协议）。`generate_text_stream`
   的返回类型逐字取实现类（`Generator[str, None, None]`）。
2. **适配器 token 存储改持既有协议**：`AiTextAdapter` 构造参数
   `token_store` 的类型由 `SecureTokenStore` 改为 `TokenStore`
   （`TYPE_CHECKING` 自 `ports/token_store` 导入）；不新建 token
   端口——`TokenStore` 已覆盖适配器实际使用的 2 方法且实现类显式实现它。
3. **用例与适配器改持 Port**：`GenerateAiTextUseCase` 与
   `AiTextAdapter` 的 `llm_provider` 构造参数类型改为 `LlmTextProvider`
   协议（`TYPE_CHECKING` 自 ports 导入）；调用点、Worker 装配、信号、
   流式回调一字未动。**不改 QML**：适配器 Slot 签名与行为不变；
   `container.py` 不改。
4. **测试口径**：新测试复用 `test_ai_text_adapter.py` 的
   `DummyThreadPool`（捕获 worker、不真正执行，`worker.run()` 同步
   驱动，确定性）；假 LLM 只实现协议 3 成员，假 token 存储只实现
   `TokenStore` 协议 3 方法，覆盖用例流式生成 + 超长截断、空流式错误、
   适配器四路配置同步、API Key 存取、真实用例 + 假 LLM 的
   `requestAiText` 端到端。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/ports/llm_text_provider.py`（新） | Protocol `LlmTextProvider`（`max_chars` / `update_config` / `generate_text_stream`） |
| `src/backend/application/usecases/generate_ai_text_usecase.py` | LLM 类型改 `TYPE_CHECKING` 自 ports 导入；模块文档串补 ADR-489 注记 |
| `src/backend/presentation/adapters/ai_text_adapter.py` | LLM / token 存储类型改 `TYPE_CHECKING` 自 ports 导入；模块文档串补 ADR-489 注记 |
| `tests/test_adr489_ai_text_llm_port.py`（新） | 10 则：真实类结构满足协议（含签名逐项比对）、静态契约×2、用例流式生成 + 超长截断、空流式错误、适配器四路配置同步、API Key 存取、端到端 requestAiText、container 仍装配真实类 |
| `docs/decisions/489-ai-text-llm-dependencies-to-port.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 489 行） |
| `docs/ARCHITECTURE.md` | `LlmTextProvider` 行（新）+ `AiTextAdapter` 行（新）：补 ADR-489 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-489 收口 |

## 验证

- 目标测试：`tests/test_adr489_ai_text_llm_port.py` +
  `tests/test_ai_text_adapter.py` +
  `tests/test_generate_ai_text_usecase.py` +
  `tests/test_adr488_registry_adapter_ports.py` +
  `tests/test_registry_adapter.py` +
  `tests/test_registry_adapter_claims.py` +
  `tests/test_adr487_registry_federation_port.py` +
  `tests/test_ott_rule_federation.py` **121 passed**
  （其中本轮新增 10 则；静态契约在改前 HEAD 上必红：旧
  `ai_text_adapter.py` 含两行 `TYPE_CHECKING` 的 integration
  导入与 `SecureTokenStore` 构造参数类型，旧
  `generate_ai_text_usecase.py` 含一行 `TYPE_CHECKING` 的
  integration 导入）；
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（489 行，0 行差异；编号 001–489 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr489.txt`）：**6688 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6678/0，+10 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- `GenerateAiTextUseCase` 仍 `TYPE_CHECKING` 持有 `CharStatsRepository`——
  但它早已是 `ports/char_stats_repository.py` 的 Port 协议，非 integration
  直引；`AiTextAdapter` 仍持有 `GenerateAiTextUseCase`（application 层
  用例）与 `RuntimeConfig`（配置层），二者均在 Presentation 允许的依赖
  方向内，不属 Integration 直引。
- `LlmTextProvider` 的三路流式实现与 `_build_prompt` / `_auth_headers`
  不在协议内：它们是实现类内部，Presentation/Application 无消费方。
- `SecureTokenStore.delete_token` 不在适配器路径上：它仍是 `TokenStore`
  协议成员（wenlai 等消费方在用），适配器只用其中 2 方法不影响协议完整性。
- `ott_script_client.py:408-410` 仍在 integration 内部回退构造
  `SecureTokenStore()`：那是 integration 层内部的缺省装配，非
  Presentation/Application 直引，不属本轮范围。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489；
  至此 Presentation 与 Application 层再无 Integration 实现类
  `TYPE_CHECKING` 直引（`snapshot_catalog_service.py` 服务层直引除外，
  见 ADR-484 注记）。
