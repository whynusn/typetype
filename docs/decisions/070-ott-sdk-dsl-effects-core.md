# ADR-070: OTT SDK 抽取第四十九批——DSL 效应原语纯判定核心，DSL 子系统收尾（Phase 3b-part49）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

DSL 子系统抽取至 part47 后，`integration/ott_dsl.py` 里只剩最后一类
未抽逻辑：效应原语——`now_unix` / `now_iso`（读时钟）、`random_int`
（调随机源）、`regex_extract` / `regex_replace`（经子进程跑正则）。
它们不是纯函数，无法像前面 42–47 批那样整段平移；但其中大半仍是
纯判定：时钟转换、随机上下界守卫、正则长度与嵌套量词守卫、执行
失败折叠。把纯判定抽走、把效应注入留在调用方，DSL 子系统即告
收尾：此后 ott_dsl 不再拥有任何原语逻辑，只剩效应注入、原语表
装配与求值器包装。

## 决策

- `ott_sdk/dsl_effects.py` 新增纯判定核心，自身不读时钟、不调随机源、
  不启动子进程（仅标准库 `datetime` 类型与 dsl_value 守卫）：
  `unix_from_epoch`（epoch 取整）、`iso_from_datetime`（ISO 文本）、
  `random_int(min_v, max_v, randint)`（严格 int 守卫、上下界判定，
  随机源注入）、`regex_input_allowed`（长度上限与嵌套量词守卫，
  上限与判定函数均由调用方传入）、`regex_extract` /
  `regex_replace`（严格守卫 + 失败折叠）。
- `integration/ott_dsl.py` 改为薄壳：删除全部 `_p_*` 别名块与
  `_regex_worker` 守卫实现，原语表 `PRIMITIVES` 直引 ott_sdk 各模块；
  效应适配只剩 6 个小函数（`_p_now_unix` / `_p_now_iso` /
  `_p_random_int` / `_regex_runner` / `_p_regex_extract` /
  `_p_regex_replace`；位移上限薄壳 `_p_bit_shift` 另计）；
  子进程通道 `_run_regex`、常量（`MAX_*` / `REGEX_TIMEOUT_S` /
  `REGEX_WORKER_PATH`）、`DslError`、`evaluate` / `run_steps` 包装
  保持不变（`ott_rule_interpreter` 仍 import `_run_regex`，测试仍
  import `REGEX_WORKER_PATH` / `MAX_STEPS`）。
- `tests/test_ott_sdk_dsl_effects.py` 新增纯判定测试（注入替身时钟值/
  随机源/正则执行器，不碰真实时钟、随机与子进程）：转换截断与
  ISO 文本、随机源注入与坏界拒绝、正则守卫三路拒绝且拒绝时不调
  执行器、extract/replace 失败折叠不对称、非 str 守卫。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `random_int` 上下界是严格 int（bool 显式排除，复用 `require_int`），
  不做宽松归一化；`lo == hi` 合法，`lo > hi` 报错。
- 正则守卫拒绝时不调用执行器；执行器返回 None 或非 str 按失败计。
- extract 失败折叠为空串，replace 失败折叠为原文本：两者不对称是
  原口径，不得统一。
- 本模块不硬编码正则长度上限（`REGEX_MAX_INPUT_CHARS` 仍由
  regex_worker 导出、调用方传入）与嵌套量词判定（调用方传入
  `_has_nested_quantifier`），不 import regex_worker。
- SDK 效应函数抛 `DslValueError`，经求值器包装层转为对外 `DslError`，
  DSL 对外错误身份不变；正则失败折叠本身不抛错。
