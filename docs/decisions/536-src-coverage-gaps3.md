# ADR-536: `src/` 四处 90%+ 模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/application/usecases/generate_ai_text_usecase.py`、`src/backend/application/usecases/text_session_usecase.py`、`src/backend/application/usecases/load_text_usecase.py`、`src/backend/config/text_source_config.py` 四处剩余单点盲区目标测试收口（`tests/test_adr536_src_coverage_gaps3.py` 新增 13 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-535（`src/` 七处 90%+ 模块收口，其已知局限点名下一处缺口即本轮四处）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-535 轮，`hidden_files/coverage_adr535_src.txt`）显示 `src/` 整体 80%；四处模块各仅剩最后 1–2 处盲区，均为 90%+ 近失模块：
- `application/usecases/generate_ai_text_usecase.py` 95%，仅剩 71->75 一处分支与 77 行：`_trim_to_length` 里超长且前 max_chars 内无句末标点时循环穷尽的弧（71->75）与无标点硬截断 `return text[:max_chars]`（77 行）从未走过——既有测试只喂带标点或未超长的文本，截断路径只走到标点截断。
- `application/usecases/text_session_usecase.py` 98%，仅剩 78、118 行：`_ShuffledSegmentProvider.get_segment` 里 `start >= total` 的越界早返（78 行）与 `TextSessionUseCase.handle` 属性（118 行）从未走过——既有测试只取界内段，`get_segment` 经 use case 层钳制后 start 恒小于 total；handle 属性从未被读取。
- `application/usecases/load_text_usecase.py` 95%，仅剩 138、148-149 行：`_extract_segment_no` 里 `marker_index >= len(lines)` 的防卫早返（138 行）与 `_unicode_bias` 里码点 0 原样保留分支（148-149 行）从未走过——公共路径上 marker_index 恒为 `_find_segment_marker_index` 返回的有效下标或 -1，138 行不可达；正文字符码点恒大于 0，码点 0 只出现在 NUL 字符。
- `config/text_source_config.py` 95%，仅剩 57 行：`TextSourceConfig.get_source_options` 的返回语句从未执行——既有测试只覆盖 `from_dict` 与 `get_source`，该方法在生产代码中也无调用方（QML 契约的 `get_source_options` 由 gateway 侧另行实现，见已知局限）。
- 选取理由：四处均为 90%+ 近失模块，盲区合计 6 处行/弧，全部可在进程内无网络收口（无 Qt 事件循环依赖）；一次收口四处，`src/` 100% 模块数 +4，符合 ADR-532“多处同类缺口一轮收口”的做法。

## 决定

1. **新测试 `tests/test_adr536_src_coverage_gaps3.py` +13 则**，分四组：
- generate_ai 超长截断 ×3（`_trim_to_length`，fake LLM 直供流式块）：
- 超长且前 max_chars 内无标点 → 循环穷尽、硬截断 `text[:10]`（30 个 `a`、max_chars=10）；
- 范围内有多个标点 → 截到最后一个（`a。b。…`、max_chars=10 → `a。b。`，锁定 break 不回扫）；
- 对照：未超长原样返回。
- text_session 越界与 handle 属性 ×3：
- `_ShuffledSegmentProvider.get_segment` start == total → `""`；
- start > total → `""`；
- `TextSessionUseCase.handle` 返回注入的同一 TextHandle（`is` 断言）。
- load_text 防卫分支与 NUL 字符 ×5：
- `_extract_segment_no` marker_index 越界（== len(lines)）→ `""`（直接调用，公共路径不可达）；
- marker 行不含段号标记 → `""`（三元 else 弧）；
- 对照：marker 行含段号 → 返回捕获组 `12`；
- `_unicode_bias("\x00a")` → `"\x00`"`（码点 0 原样保留、其余字符照常 -1 偏移）；
- 剪贴板端到端：皇叔体正文含 NUL 字符 → 解码成功、NUL 保留、段号 `1`。
- text_source_config 选项列表 ×2（`TextSourceConfig` 直供 sources）：
- 两条目 → 逐条返回 `{"key", "label", "isLocal": True}`；
- 空配置 → `[]`。
2. **生产代码一字不动**：四模块的截断、乱序段取、剪贴板解析、来源选项语义均未改；只加测试锁定。ARCHITECTURE.md 未动——四模块各节的事实（AI 文本截断口径、会话乱序口径、剪贴板加载口径、文本源配置口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 536 行）。

## 验证

- 目标测试：`tests/test_adr536_src_coverage_gaps3.py` **13 passed**（首轮一次写对）。
- 覆盖率：定向覆盖跑（相关既有测试 + 本文件共 157 则）后四模块**全部 100%**：`generate_ai_text_usecase.py` 47 句 / 18 分支、`text_session_usecase.py` 104 句 / 22 分支、`load_text_usecase.py` 82 句 / 22 分支、`text_source_config.py` 22 句 / 0 分支，0 缺失、0 未走完。全量 `coverage --branch`（`hidden_files/coverage_adr536_full_run.log`，本轮全量 8132 passed）后（`hidden_files/coverage_adr536_src.txt`），四模块同样**全部 100%**。`src/` 整体 80%（19780 句、3482 缺失、5950 分支、783 未走完；缺失 −7、未走完 −5）。
- 变异探针（`hidden_files/probe_adr536_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr536_src_gaps.log`）：
- 变异 M1：generate_ai 硬截断 `text[:max_chars]`→`text[:max_chars - 1]`→1 则失败（少截 1 字符）。
- 变异 M2：generate_ai 删 `break`→1 则失败（循环回扫到更早标点，`a。b。` 变 `a。`）。
- 变异 M3：text_session 删 `start >= total` 越界守卫→**预期无操作**（13 全过）：`actual_length = min(length, total - start) <= 0`，range 为空、仍返回 `""`；78 行是纵深防御，行为上被 `min` 钳制兜底——测试仍覆盖该行（行覆盖以覆盖率实测为准），与 ADR-535 M10 同款。
- 变异 M4：text_session `handle` 属性改返回 `None`→1 则失败（`is` 断言）。
- 变异 M5：load_text 删 marker_index 越界守卫→1 则失败（`lines[marker_index]` 抛 IndexError）。
- 变异 M6：load_text 删码点 0 守卫→2 则失败（`chr(-1)` 抛 ValueError，直接与剪贴板两则同落）。
- 变异 M7：text_source_config `isLocal` 改 False→1 则失败。
- 变异 M8：load_text `match.group(1) if match else ""`→`match.group(1)`→1 则失败（无匹配时抛 AttributeError）。
- 7 变异抓获 + 1 预期无操作；恢复后 13 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（536 行）；编号 001–536 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr536.txt`）：**8132 passed / 0 failed**（上轮 8119/0，+13 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8132 passed，1 warning）与无覆盖跑（8132 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `_ShuffledSegmentProvider.get_segment` 78 行的越界守卫是纵深防御：`actual_length = min(length, total - start)` 在 start >= total 时恒 <= 0，删之不改变可观测行为；本轮测试覆盖该行，但不证明其不可或缺。
- `_extract_segment_no` 138 行的越界守卫与 140 行三元 else 弧在公共路径上不可达：marker_index 恒为 `_find_segment_marker_index` 返回的有效下标或 -1（-1 走无标记分支），marker 行恒匹配段号模式；本轮以直接调用锁定防卫语义，若后人重构调用方使之可达，测试即转为回归测试。
- `get_source_options` 在生产代码中无调用方：本轮只锁定其返回口径，不判定该 API 是否应保留或删除；若后人确认无用，可删 API 与本轮对应测试。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr536_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`update_checker.py` 97% 余 6 处、`script_safety.py` 96% 余 8 处、`typing_events.py` 94%），或收口 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
