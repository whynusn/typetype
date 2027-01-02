# ADR-596: regex_worker.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`regex_worker.py` 剩余单点盲区目标测试收口（`tests/test_adr596_src_gaps.py` 新增 33 则）；生产代码零改动；QML 一字未动
> 前置：ADR-595（其“下轮候选”点名 regex_worker.py 37 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-595 轮）显示 `src/backend/integration/regex_worker.py` 68%（121 句 / 37 缺失 / 9 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_ott_rule_interpreter.py` 的 `TestRegexWorkerProtocol`）只覆盖了 `_has_nested_quantifier` 的基础拒绝/放行、`_run` 的 SIGALRM 超时与子进程搜索 + 嵌套拒绝；`_has_nested_quantifier` 的组外分隔符/未闭合右括号/父组传播、`_run` 的超限/嵌套拒绝直调/replace/re.error/TimeoutError/无匹配/命名组/group(1)/IndexError/无 alarm、`main()` 整函数与 `__main__` 接线行从未在 pytest 进程内被驱动。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。子进程执行路径既有测试已覆盖，但 coverage 只计量 pytest 进程内执行，故 `main()` 须在进程内驱动（stdin 替身 + `capsys`，`__main__` 行以 `runpy.run_path` 就地跑，ADR-529/530 同款）；无 alarm 平台一侧以 `types.SimpleNamespace` 替身锁定；`TimeoutError` 一侧以 `re.search` 替身抛错锁定，不依赖真实 1s 超时。
- 本轮缺口逐项（ADR-595 轮全量报告），按函数分组：
- `_has_nested_quantifier`：70->73（`|` 在组外：`if stack:` 为假一侧）、77-78（未闭合 `)`：`if not stack:` 一侧）、88-91（父组传播：内组闭合后向父组置 `has_quant`）。
- `_run`：113（`input_too_large` 返回）、115（`nested_quantifier` 返回）、119->122（无 `signal.alarm` 一侧）、124（replace 返回）、133（`re.error`）、136-147（无匹配/命名组/group(1)/IndexError 四路）。
- `main()`：151-167（整函数从未在进程内调用）。
- `__main__`：171（接线行只在子进程里执行过，coverage 不计量）。
- 定向覆盖跑（仅本文件 + 既有 `test_ott_rule_interpreter.py`）实测 0 缺失，与全量报告一致，无报告外追加行。

## 决定

1. **新测试 `tests/test_adr596_src_gaps.py` +33 则**，分 3 组：
- A `_has_nested_quantifier` 盲区 ×7：组外 `|`（A1，70->73）；未闭合 `)` 三形（A2，77-78）；内组量词向父组传播（A3，88-89：`((a)+b)` 不拒绝）；内组 `has_quant` 向父组传播（A4，90-91：`((a+)b)` 不拒绝）；传播后外组再加量词即拒绝（A5，`((a)+b)+` 与 `((a+)b)+` 均拒绝）；多字符分支歧义（A6，`(a|aa)+`、`(a|ab)+`）；特殊字符分支歧义（A7，`(a|.)+`）。
- B `_run` 各路 ×15：pattern 超限（B1，113）、text 超限（B2，113）；嵌套拒绝直调（B3，115）；replace（B4）与 replace DOTALL（B4b，124）；re.error 两形（B5 `(`、B6 `*`，133）；`re.search` 替身抛 `TimeoutError`（B7，135）；无匹配（B8，136-137）；命名组 + `None` 值转 `""`（B9，139-143）；无名分组取 `group(1)`（B10，144-145）；无分组匹配走 `IndexError`（B11，146-147）；无 alarm 替身（B12，119->122，两处 `hasattr` 守卫均为假一侧）；`_timeout_handler` 直调抛错（B13）；`alarm(0)` 复位断言（B14）；搜索 DOTALL（B15，`a(?P<x>.)b` 跨换行）。
- C `main()` 与 `__main__` ×11：搜索打印命名组（C1）、replace 打印内容（C2）、pattern 非 str（C3）、text 非 str（C4）、非法 op（C5）、repl 非 str（C6）、非法 JSON（C7）、stdin 抛 `OSError`（C8）、空 stdin 走 `{}` 默认（C9）、`runpy` 以 `__main__` 之名就地执行、`SystemExit(0)`（C10，171 行）。
2. **测试夹具**：`_main_with_stdin()` 以 `StringIO` 替 stdin + `capsys` 读 stdout，返回（返回码，解析后 JSON）；`_FailingStdin` 的 `read()` 恒抛 `OSError`；B7 以 `monkeypatch.setattr(regex_worker.re, "search", …)` 替 search（既有超时测试同款手法，`monkeypatch` 负责恢复）；B12 以 `types.SimpleNamespace()` 替整个 `signal` 模块属性。
3. **覆盖率**：`regex_worker.py` 68%→100%（121 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 33 passed（0.36s；与既有 `test_ott_rule_interpreter.py` 同跑 124 passed）。
- ruff check 与 format --check 全仓通过（目标测试文件经 `ruff format` 一次整理后复跑仍 33 passed）。
- 变异探针 `hidden_files/probe_adr596_src_gaps.py`：31 个，抓获 30，预期无操作 1，问题 0（日志 `hidden_files/probe_adr596_src_gaps.log`）。P03（`)` 闭合时 `if quant_after: stack[-1]["has_quant"] = True`，88-89 行）为冗余置位等价变异：quant_after 为真时，紧邻的量词字符必在下一轮循环里经 `ch in "+*{"` 分支对同一父组再置一次真，两次置位之间没有任何代码读 `has_quant`（它只在组闭合时读，而量词字符必在父组闭合之前被扫描），故测试理应不抓获——探针脚本以 `EXPECTED_NOOP` 显式登记，复跑 30/30 + 1/1。首轮 29/31 + 2 问题：P03 上述等价性（改登记为预期无操作）与 P07（B1/B2 的超限输入长度由导入的常量推导，探针改大常量时测试输入跟着变大、变异抓不到；改为字面量 `10_001` 锁定，P07 复跑即抓获）；探针全程恢复校验哈希一致。探针脚本本身无反斜杠（`py_compile` + 全文件反斜杠计数 0 校验，AGENTS.md 教训）。
- 全量（覆盖跑）：10390 passed / 0 failed（上轮 10357，+33 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：regex_worker.py 68%→100%（37→0 缺失、9→0 未走完弧）；src/ 整体 98%（300→263 缺失、96→87 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-595 轮相同）。

## 已知局限

- `main()` 对非 dict 的 JSON 载荷（如 `[1,2]`、`"abc"`）会抛未捕获的 `AttributeError`（`payload.get` 不存在）：`except` 只收 `(JSONDecodeError, ValueError, OSError)`；本轮只锁行为、不改实现，修复留后续轮次（子进程调用方 `ott_dsl` 只发 dict 载荷，生产路径不受影响）。
- P03 的冗余置位（88-89 行）经探针验证为行为等价：与 94-96 行的量词字符扫描重复置位；本轮不删实现（删改生产代码超出目标测试收口口径），留后续轮次视情况清理。
- B14 的 `alarm(0)` 复位断言依赖“同一进程内此前无残留 alarm”：本仓只有 regex_worker 测试用 alarm，且既有超时测试的 finally 均复位；若后续测试引入新的 alarm 使用，须保持 finally 复位。
- 各测试只锁 `regex_worker.py` 的分支逻辑，不覆盖真实灾难性回溯模式的墙钟耗时（1s 自限由既有 `test_worker_self_timeout_alarm` 以真实 SIGALRM 覆盖）与 Windows 无 alarm 平台的真实执行（以替身锁定分支）。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-596 轮：wenlai_provider.py 32 行、wenlai_gateway.py 17 行，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`regex_worker.py` 的 37 行缺失全部是“从未在 pytest 进程内被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——C10 锁死的非 dict 载荷 `AttributeError` 与 P03 锁死的冗余置位除外，已记入已知局限。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有 `test_ott_rule_interpreter.py`）实测 0 缺失，与全量报告一致，无报告外追加行。
- 超限输入长度必须取字面量、不能由导入的常量推导（P07 教训）：由常量推导的测试输入会随被测常量一起漂移，变异探针改大常量时测试跟着放宽、抓获失效；字面量 `10_001` 把“上限为 10_000”这一行为本身锁死，常量若有意改动，测试失败会强制人工复核。
- `main()` 的 `__main__` 接线行以 `runpy.run_path` 就地跑（ADR-529/530 同款）：子进程跑能验证功能、但 coverage 不计量子进程，进程内 `runpy` 才能同时覆盖接线行并断言 `SystemExit(0)` 与 stdout。
