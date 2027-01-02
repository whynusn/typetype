# ADR-548: integration/ott_rule_interpreter.py 剩余单点盲区目标测试收口（+ 三处不可达分支定性）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：integration/ott_rule_interpreter.py 剩余单点盲区目标测试收口（`tests/test_adr548_src_gaps.py` 新增 17 则）+ 三处不可达分支定性 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-547（src/ 五处叶模块收口，其摘要点名下一处缺口即本轮解释器模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-547 轮，`hidden_files/coverage_adr547_src.txt`）显示 `src/` 整体 82%（19780 句、3177 缺失、5950 分支、619 未走完），其中 `integration/ott_rule_interpreter.py` 87%（188 句 / 19 缺失 / 76 分支 / 12 未走完），缺失行全部集中在三处语义：
- `_extract_regex` 的空 pattern/text 回空（145 行）、超长文本截断（147 行）、嵌套量词拒收（149 行）、子进程返回 None 回空（152 行）、content 分支取 content（156-158 行）与非字符串 content 回空（159 行）未走过——既有测试只覆盖命名正则正常提取主路径，守卫/截断/拒收/空结果四类语义从未验证。
- `_extract_css_selector` 的空 html/selector 回空（169 行）与 bs4 缺失回空（172-173 行）未走过——既有测试只覆盖正常选择器提取，空输入与依赖缺失语义从未验证。
- `list_entries` 的 URL 校验失败且 DNS 失败回 None（294 行）、分页 URL 失效且 DNS 失败回已抓条目（337-338 行）与 DNS 正常时 break（339 行）、单页超 MAX_TOTAL_ENTRIES 截断（355 行）未走过——既有测试只覆盖正常分页、空页终止与网络失败回 None，分页中途 URL 失效与总量截断语义从未验证。
- `_pin_url` 的 plan rejected 回空（389 行）与 `_fetch` 的 pin 失败回 None（426 行）未走过——既有测试只覆盖 pin 成功与 HTTP 失败路径，pin 前置拒绝语义从未验证。
- 选取理由：该模块是 ADR-547 轮覆盖表上 87% 的最大单模块剩余缺口（19 行 + 12 弧），全部可在进程内无网络收口；一次收口一处，符合 ADR-532 的做法。同期 99% 的 `text_load_coordinator.py`（仅余 436 行）与 98% 的 `pinning.py`（仅余 106-107 行）经核查均为不可达分支，见“不可达定性”。

## 决定

1. **新测试 `tests/test_adr548_src_gaps.py` +17 则**，分四组：
- 命名正则守卫 ×7：
- `_extract_regex`：空 pattern 与空 text 各回 {}（145 行）。
- 文本 10001 字时先截断到 10000 字再进子进程（147 行；mock `_run_regex` 捕获实参断言长度，返回 groups 阳性对照）。
- 嵌套量词 `"(a+)+"` 回 {}，且 `_run_regex` 不被调用（149 行；mock 设为调用即断言失败）。
- `_run_regex` 返回 None 回 {}（152 行）。
- `_run_regex` 返回 `{"content": "hello"}` 时回 `{"content": "hello"}`（156-158 行）；返回 groups 非 dict 且 content 非字符串时回 {}（159 行）。
- CSS 提取 ×3：
- `_extract_css_selector`：空 html 与空 selector 各回 ""（169 行）。
- `sys.modules["bs4"] = None` 使 `from bs4 import BeautifulSoup` 抛 ImportError，回 ""（172-173 行）。
- 分页与 DNS ×4：
- `socket.getaddrinfo` 全抛 gaierror 时，`list_entries` 对 `https://example.com/api` 回 None 且一次 HTTP 请求都不发（294 行；`validate_url` 因 DNS 解析失败拒绝，`_url_dns_failed` 判真）。
- 第 2 页 URL 校验失败：mock 模块级 `validate_url` 使 `?page=2` 恒假，`_url_dns_failed` 为真时回第 1 页已抓的 1 条且只发 1 次请求（337-338 行）；`_url_dns_failed` 为假时 break，同样回 1 条且只发 1 次请求（339 行）。
- 单页 1001 条时在第 1000 条后 break，恰回 1000 条（355 行；`MAX_TOTAL_ENTRIES`）。
- pin 与取数 ×3：
- `_pin_url("", {})` 与 `_pin_url("http://[::1", {})` 均回 `(None, {})`（389 行；空串与 urlparse 抛错均使 `prepare_pin` 判 rejected）。
- mock `_pin_url` 回 `(None, {})` 时 `_fetch` 回 None 且 client 一次不调（426 行）。
2. **不可达定性（不改生产代码）**：
- `text_load_coordinator.py` 436 行（`load_random_slice` 重置后 `if not unvisited: return`）：425 行已守 `total <= 1` 直接返回，走到重置分支时 total ≥ 2；重置后 `unvisited = [i for i in range(1, total + 1) if i != current]`，total ≥ 2 保证至少一个 i ≠ current，unvisited 恒非空。`total` 与 `current` 各只读一次进局部量，无中途变化的可能。该分支恒不可达，是纵深防御，不删。
- `pinning.py` 106-107 行（`pinned_manifest_url` 的第二处 `urlparse` try/except）：同一 URL 已在 `_raw_parts`（70 行）成功解析过——`urlparse` 是纯函数，同输入同结果；且 `_raw_parts` 捕获同一组异常（ValueError, OSError）后回 None，能走到 104 行说明第一次解析已成功，第二次不可能抛错。该分支恒不可达，是纵深防御，不删。
- `ott_rule_interpreter.py` 396 行（`_pin_url` 的 `outcome.kind != "pinned"` 回原 URL）：`plan.kind == "resolve"` 要求 http + host 非空 + 非字面量 IP（`prepare_pin`）；同一 URL 再进 `build_pinned_url` 时，unchanged 的三条出路（https / 无 host / 字面量 IP）全被 plan 的判定排除，只剩 rejected（空解析结果 / 被拦截 / 端口非法）与 pinned 两种；396 行在 rejected 已拦截后恒为假。该分支恒不可达，是纵深防御，不删。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr548_src_gaps.py` **17 passed**（首轮一次全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（267 则：新测试 17 则 + 五模块既有测试文件 250 则）后 `ott_rule_interpreter.py` 99%（仅余 396 行，见“不可达定性”）；全量 `coverage --branch`（`hidden_files/coverage_adr548_full_run.log`，见下）后三模块：ott_rule_interpreter.py 99%（仅余 396 行）、pinning.py 98%（仅余 106-107 行）、text_load_coordinator.py 99%（仅余 436 行）；`src/` 整体 82%（19780 句、3159 缺失、5950 分支、608 未走完，见 `hidden_files/coverage_adr548_src.txt`）。与 ADR-547 轮相比行缺失 −18（3177→3159）、未走完弧 −11（619→608）；本轮缺口清单的目标行/弧除 396、436 与 106-107 三处不可达外已全部消除。
- 变异探针（`hidden_files/probe_adr548_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr548_src_gaps.log`）：
- 变异 **14 个：抓获 14，预期无操作 0，问题 0**。
- 探针教训：`break` 改 `continue` 不抓获——守卫在循环体顶且其后只有落袋路径，continue 跳过落袋与 break 退出在行为上等价；应变异守卫条件本身（`if False`）才可观测（E12 改锚后重跑抓获）。
- 全量：**8406 passed / 0 failed**（上轮 8389/0，+17 恰为本轮新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 Python 3.14 tarfile DeprecationWarning（test_update_adapter.py，与本轮无关）。
- 覆盖跑差异说明：覆盖全量跑为 8405 passed / 1 failed（`test_every_scenario_passes` 的 `app-typing-keyboard-nav` 场景：列表行 `listPanelRow` 未定位到，焦点断言失败），与无覆盖跑不一致——本轮生产代码与 QML 一字未动，同一场景在无覆盖全量跑与单独重跑（6 passed）中均通过，判定为 coverage 采集引入的时序抖动（既有环境性失败，非新增回归）；详见 `hidden_files/scenario_rerun_adr548.log`。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `ott_rule_interpreter.py` 396 行、`text_load_coordinator.py` 436 行与 `pinning.py` 106-107 行不可达，见“决定”第 2 条；本轮不删、不改生产代码。
- `src/` 整体仍约 82%：下一处缺口须以本轮全量覆盖表再选（如 87% 的 `char_stats_service.py` 34 行缺失、86% 的 `registry.py` 29 行缺失，或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
