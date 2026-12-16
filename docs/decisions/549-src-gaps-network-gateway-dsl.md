# ADR-549: 三处近失叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：三处近失叶模块剩余单点盲区目标测试收口（`tests/test_adr549_src_gaps.py` 新增 19 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-548（解释器模块收口，其“已知局限”点名下一处缺口为 87% 的 `char_stats_service.py` 与 86% 的 `registry.py`，本轮先收口三处更小的 80–84% 叶模块）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-548 轮，`hidden_files/coverage_adr548_src.txt`）显示 `src/` 整体 82%（19780 句、3159 缺失、5950 分支、608 未走完），其中三处叶模块各剩个位数缺失行，全部可在进程内无网络收口：
- `infrastructure/network_errors.py` 80%（10 句 / 2 缺失）：`NetworkHttpStatusError.__init__`（13-14 行）从未走过——既有测试只在 `test_api_client.py` / `test_wenlai_provider.py` 里引用该类做类型断言，从未实例化校验状态码与消息的携带语义。
- `application/gateways/local_article_gateway.py` 80%（25 句 / 5 缺失）：`get_article`（15 行）/ `load_content`（18 行）/ `resolve_article_path`（33 行）/ `delete_article`（36 行）/ `rename_article`（39 行）五个纯转发方法未走过——既有 `test_gateway_delegates_to_repository` 只覆盖其余五个方法（list/save/load_segment/count），漏掉的五处恰好是网关另一半转发面。
- `integration/ott_dsl.py` 84%（81 句 / 11 缺失 / 3 未走完）：`_run_regex` 的子进程失败五路（超时/OSError 回空 134-135 行、非零退出回空 137 行、非 JSON 输出回空 140-141 行、非 dict / ok 为假回空 143 行）、`_regex_runner` 的空结果一路（175 行）与 `_evaluate` 的引擎错误转换一路（271-274 行）未走过——既有测试只覆盖正则子进程成功路径与 `evaluate` / `run_steps` 的公开错误转换，`_evaluate`（引擎抽至 `ott_sdk.dsl_engine` 后留下的薄包装）已无调用方，属遗留包装。
- 选取理由：三处均为 80–84% 的小模块，缺口行数少（2 + 5 + 11）、语义单一（错误携带 / 纯转发 / 失败回空与错误转换），一次收口三处，符合 ADR-532 的做法。87% 的 `char_stats_service.py`（34 行缺失）与 86% 的 `registry.py`（29 行缺失）缺口更大，留待后续轮次。

## 决定

1. **新测试 `tests/test_adr549_src_gaps.py` +19 则**，分三组：
- 网络错误 ×3：
- `NetworkHttpStatusError(404, "not found")` 携带 status_code 与消息文本，且是 `NetworkError` 子类（13-14 行）。
- 其余四类网络错误（超时/解析/请求/目录服务）均可实例化、消息原样、均属 `NetworkError`。
- `SubmitScoreError` 是普通 `Exception`、不是 `NetworkError`（分类学锁定）。
- 本地长文库网关 ×5：
- `get_article` / `load_content` / `resolve_article_path` / `delete_article` / `rename_article` 各以 MagicMock 仓库验证转发：返回值原样透传、调用参数原样透传；`resolve_article_path` 另验 None 透传，`delete_article` 另验 False 透传（15、18、33、36、39 行）。
- DSL 子进程与求值 ×11：
- `_run_regex`：mock `subprocess.run` 使其抛 `TimeoutExpired` / `OSError`、回非零退出、回非 JSON 输出、回非 dict 结果、回 `{"ok": false}` 时均回 None；回 `{"ok": true, "content": "x"}` 时原样回 dict（阳性对照；134-135、137、140-141、143、144 行）。
- `_regex_runner`：mock `_run_regex` 回 None 时回 None（175 行）；回非字符串 content 时回 None（177 行已覆盖，作对照）。
- `_evaluate`：直接调用遗留包装，`{"fn": "str", "args": [42]}` 回 `"42"`（272 行）；未知原语与预算耗尽（`CallBudget(max_calls=0)`）均使 `DslEngineError` 转为 `DslError`（273-274 行）。
2. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr549_src_gaps.py` **19 passed**（首轮一次全过；ruff check 过，format 初版 1 处已修）。
- 覆盖率：定向覆盖跑（92 则：新测试 19 则 + 六模块既有测试文件 73 则）后三模块全部 100%（`network_errors.py` 10/10、`local_article_gateway.py` 25/25、`ott_dsl.py` 81/81，分支 6/6）；全量 `coverage --branch`（`hidden_files/coverage_adr549_full_run.log`，见下）后三模块仍为 100%，`src/` 整体 82%（19780 句、3141 缺失、5950 分支、605 未走完，见 `hidden_files/coverage_adr549_src.txt`）。与 ADR-548 轮相比行缺失 −18（3159→3141）、未走完弧 −3（608→605）；本轮缺口清单的目标行/弧已全部消除。
- 变异探针（`hidden_files/probe_adr549_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr549_src_gaps.log`）：
- 变异 **15 个：抓获 15，预期无操作 0，问题 0**。
- 全量：**8425 passed / 0 failed**（上轮 8406/0，+19 恰为本轮新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 Python 3.14 tarfile DeprecationWarning（test_update_adapter.py，与本轮无关）。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_evaluate`（`ott_dsl.py` 270-274 行）已无调用方，是引擎抽取后留下的遗留薄包装；本轮只以直接调用锁定其错误转换语义，不删（删除属清理类改动，另立 ADR）。
- `src/` 整体仍约 82%：下一处缺口须以本轮全量覆盖表再选（如 87% 的 `char_stats_service.py` 34 行缺失、86% 的 `registry.py` 29 行缺失）。
