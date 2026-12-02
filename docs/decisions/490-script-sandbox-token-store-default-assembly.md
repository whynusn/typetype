# ADR-490: ScriptSandbox 凭据存储缺省装配收口 — 移除 integration 内部的 SecureTokenStore 懒构造

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`ScriptSandbox._resolve_secrets` 的凭据存储缺省装配收口——删除 integration 内部懒构造 `SecureTokenStore()` 的回退，未注入 token store 时声明凭据即整体失败（fail-closed）；缺省装配只在 `container.py` 组合根做 + 新测试 `tests/test_adr490_script_sandbox_token_store_port.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-489（AiTextAdapter / GenerateAiTextUseCase 的 LLM 依赖下沉；明确把 `ott_script_client.py:408-410` 的 integration 内部回退构造 `SecureTokenStore()` 定性为“已知遗留，留待后续轮次单独处理”。本轮就是那个后续批次。遗留链至此收口：478→479→480→481→482→483→484→485→486→487→488→489→490）。

## 背景

ADR-489 收口时，Presentation 与 Application 层已再无 Integration 实现类直引，唯一剩下的缺省装配在 integration 层内部：

- `ott_script_client.py:408-410`——`ScriptSandbox._resolve_secrets`
  在 `self._token_store is None` 时懒导入并构造具体类
  `SecureTokenStore()` 再解析凭据。

这不是跨层直引（integration 内部构造同层具体类本身不违反依赖规则），但它是一处隐式缺省装配：调用方不传 store 也能“正常工作”，真实装配点被藏进使用方；且全层扫描确认它是 integration 层唯一一处函数体内懒导入具体 integration 模块——其余同层构造均为模块顶层显式导入。按 ADR-482/483/484 同款“缺省装配只在组合根、未注入即 fail-closed”口径收口。

## 实测发现：改前先确认回退是否有人在用

- 生产路径从不触发回退：`container.py` 在组合根构造一次
  `SecureTokenStore()`（`infra.token_store`），传给
  `OttFederationProvider(token_store=infra.token_store)`，联邦再以
  `token_store=self._token_store` 传给 `ScriptSandbox`；便捷函数
  `execute_script()` 不接受 `secret_names`，也走不到凭据路径。
- 测试路径从不触发回退：`tests/test_ott_script_client.py` 中所有声明
  凭据的用例均显式注入 `FakeTokenStore`（`token_store=...`）；无
  store 的用例均不声明凭据。
- 回退的失败结局与删除后一致：回退构造的真实 store 对未存过的凭据名
  `get_token` 返回 `None`，`_resolve_secrets` 同样返回 `None` →
  `execute_strict` 返回 `None`、`execute` 折叠为 `[]`。删除回退后，
  未注入时直接返回 `None`，调用方看到的结局一字不变，只是少一次
  真实 store 的构造与磁盘读取。
- `execute_strict` 的 `None` 语义已就位：执行层失败，联邦层据此把该
  script 源计入刷新失败，用户看到「刷新失败，当前显示缓存快照」，
  而不是把脚本静默当作空结果算成功（AGENTS.md §8 同款规则）。

## 决定

1. **删除回退**：`_resolve_secrets` 中 `self._token_store is None`
   时不再懒导入/构造 `SecureTokenStore()`，改为记一条 warning
   （`[ScriptSandbox] 未注入 token store，无法解析凭据，拒绝执行`）
   后返回 `None`。未声明凭据（`secret_names` 为空）与 Windows 分支
   一字未动。
2. **不改装配**：`container.py` 的组合根装配、`OttFederationProvider`
   向 `ScriptSandbox` 的透传、`execute_script()` 便捷入口均不动；
   `ScriptSandbox.__init__` 的 `token_store: TokenStore | None = None`
   签名不动（`TokenStore` 仍为 `ports/token_store.py` 的 Port 协议，
   `TYPE_CHECKING` 导入）。**不改 QML**：凭据解析只在脚本执行链内部，
   无界面触点。
3. **测试口径**：新测试 8 则——静态契约×2（本文件不再导入/构造
   `SecureTokenStore`；全 integration 层再无函数体内懒导入具体
   integration 模块）、未注入时 `_resolve_secrets` / `execute_strict`
   / `execute` 三级 fail-closed、未声明凭据不碰 store、注入的
   store 仍被采用（正向对照）、组合根仍装配真实 store（container
   构造一次 + 联邦透传给沙箱）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/integration/ott_script_client.py` | `_resolve_secrets` 删除懒构造回退（未注入记 warning 返回 None）；类文档串与方法文档串补 ADR-490 注记 |
| `tests/test_adr490_script_sandbox_token_store_port.py`（新） | 8 则：静态契约×2、三级 fail-closed、未声明凭据不碰 store、注入 store 正向对照、组合根装配静态检查 |
| `docs/decisions/490-script-sandbox-token-store-default-assembly.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 490 行） |
| `docs/ARCHITECTURE.md` | `ScriptSandbox` 行：补 ADR-490 注记 |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-490 收口 |

## 验证

- 目标测试：`tests/test_adr490_script_sandbox_token_store_port.py` +
  `tests/test_ott_script_client.py` +
  `tests/test_adr489_ai_text_llm_port.py` +
  `tests/test_ott_rule_federation.py` **113 passed**
  （其中本轮新增 8 则；静态契约在改前 HEAD 上必红，见“验证”）；
- 静态契约在改前 HEAD 上必红：`git stash` 仅还原
  `ott_script_client.py` 后，两则静态契约测试失败
  （`test_no_concrete_token_store_reference_in_script_client`、
  `test_no_lazy_concrete_import_anywhere_in_integration`），行为测试
  `test_resolve_secrets_without_store_fails_closed` 在旧 HEAD 上通过
  （旧回退对未存凭据同样返回 None，结局一致——该则是行为锁，不是
  判别器）；`git stash pop` 恢复改动后 8 则全过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（490 行，0 行差异；编号 001–490 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr490.txt`）：**6696 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6688/0，+8 恰为本轮新增测试）。首跑 6695 passed / 1 failed（`tests/ui_probe/test_scenario.py::test_every_scenario_passes`，`app-load-text-chain` 场景在离屏实机里未找到本地文库节点「打词必备单字」），与改动无涉（改动只在脚本沙箱凭据解析路径，该场景走本地载文链）；同一代码单独重跑该场景文件 6 passed、全量重跑后 6696/0，证实为场景时序抖动、既有环境性失败（首跑记录存 `hidden_files/full_run_adr490_first_red.txt` 备查）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- `ScriptSandbox` 构造参数 `token_store` 仍默认为 `None`：未注入时
  只有声明凭据的脚本执行会失败；无凭据脚本不受影响。未把参数改为
  必填——`execute_script()` 便捷入口与既有测试大量以无参构造执行无
  凭据脚本，必填会扩大改动面而无行为收益。
- `SecureTokenStore` 仍是 integration 层具体类，由 `container.py`
  组合根唯一构造；`TokenStore` Port 协议早已存在且实现类显式实现它，
  本轮不新建端口、不改实现类。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489→490；
  至此 integration 层再无函数体内懒导入具体 integration 模块，
  Presentation / Application 层再无 Integration 实现类直引。
