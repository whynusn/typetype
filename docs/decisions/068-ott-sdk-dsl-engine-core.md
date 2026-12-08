# ADR-068: OTT SDK 抽取第四十七批——DSL 求值引擎纯核心（Phase 3b-part47）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里 45 个原语至 part46 已全部抽完
（时间/随机/正则子进程三类按口径本就不属纯核心），剩下的
“求值器”本身（`_Budget` / `_evaluate` / `_resolve_refs` /
`run_steps`）仍留在解释层。它只做确定性编排：不碰时间、
随机、子进程与网络，只按上限调度原语调用，符合 ott_sdk
收敛口径；抽成纯核心后，“DSL 如何求值”口径由一处承载，
且引擎与原语表解耦，可独立测试。

## 决策

- `ott_sdk/dsl_engine.py` 新增纯核心：`EngineLimits`
  （缺省值与原常量一致：值 1 MiB、深度 32、调用 1000 次、
  步数 8、传输量 2 MiB）、`CallBudget`、`evaluate_with_budget` /
  `evaluate_expression` / `resolve_refs` / `run_pipeline`，
  原语表与上限均由调用方注入，不硬编码 45 原语表。
- `integration/ott_dsl.py` 改为薄包装：`_Budget` 为
  `CallBudget` 别名，`_evaluate` / `evaluate` / `run_steps`
  转调引擎并把 `DslEngineError` 转为对外 `DslError`，
  `_resolve_refs` 为 `resolve_refs` 别名；上限由
  `_engine_limits()` 从本模块常量组装（不得放松，
  见 AGENTS.md 陷阱）。`dsl_*` 导入按字母序重排，
  顺带使该文件 ruff 报错由 5 项降至 3 项（剩余为存量）。
- `tests/test_ott_sdk_dsl_engine.py` 新增纯函数测试
  （不引解释器、不做子进程/网络，注入小原语表）：
  字面量直通、未知原语与非 list 参数报错、参数先于原语体
  求值、原语异常转统一错误、注入上限下的深度与调用预算、
  结果值大小上限、顶层 ref 替换（不递归）、管道前置首参与
  ref 语义、空 steps 与超步数拒绝、传输量含 initial 计量。
- 调用方另以目标测试验证（未入仓）：
  `test_ott_sdk_dsl_engine.py` / `test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py`
  共 147 过，仅 `TestJsonDepthGuard` 两项失败与基线一致
  （httpx 版本口径，改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 字面量分支先判深度再判值大小，且不计调用次数；含 `fn`
  的节点先 `spend` 再校验原语名，未知原语名同样计一次调用。
- 参数递归求值先于原语体执行；原语抛出的任何异常（含
  `DslValueError`）一律转为统一求值错误，不暴露细节。
- `run_steps` 传输量从 `initial` 计起（`None` 计 0），每步
  结果累加；含 `{"ref": "body"}` 的步不再前置首参，
  `initial` 为 `None` 时亦不前置；`resolve_refs` 只替换
  顶层 args，不递归进嵌套表达式。
- 时间原语（`now_unix` / `now_iso`）、随机原语
  （`random_int`）与正则子进程原语仍不在本批内：前两者
  非确定性，正则超出纯函数边界，仍留在调用方；至此 DSL
  求值层除原语表装配与这三类原语外，已无剩余逻辑。
