# ADR-063: OTT SDK 抽取第四十二批——DSL 值类型归一化与基础算术纯核心（Phase 3b-part42）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里类型守卫（`_t_*`）、宽松归一化
（`_p_str/_p_int/_p_bool/_p_len`）、条件/比较/取反
（`_p_if/_p_eq/_p_not`）、整数二元运算工厂（`_bin_int`）、
除法/取模/位移（`_p_div/_p_mod/_p_bit_shift`）与值字节估算
（`_value_bytes`）只做确定性纯计算，不碰时间、随机、子进程、
网络与 cryptography，符合 ott_sdk 收敛口径；抽成纯函数后，
“DSL 值是什么类型、能转成什么”口径由一处承载，不再散落在
45 原语的各自实现里。

## 决策

- `ott_sdk/dsl_value.py` 新增纯核心：`value_bytes`、
  `require_str/require_bytes/require_int/require_bool`、
  `coerce_str/coerce_int/coerce_bool`、`value_len`、
  `if_value/eq_values/not_value`、`int_binop`、
  `div_int/mod_int`、`bit_shift`，统一抛 `DslValueError`。
- `integration/ott_dsl.py` 改为薄壳：导入公开名并以模块级赋值
  保留旧私有名字（`_t_str` 等），`_p_bit_shift` 只剩位移上限薄壳
  （上限取本模块常量 `MAX_VALUE_BYTES * 8`）；求值器
  `_evaluate` 的 `except Exception → DslError` 转换保持不变，
  故 DSL 对外错误身份仍是 `DslError`，解释器与测试不受影响。
- `tests/test_ott_sdk_dsl_value.py` 新增纯函数测试
  （不引解释器、不做子进程/网络）：严格守卫（含 bool 不是 int）、
  宽松归一化（含 bytes replace 解码与 str 转 int 的空白/符号口径）、
  条件/比较/取反、地板除法与取模、位移上限与负位移右移、
  值字节估算（含 int 字节数与不可序列化计 0）。
- 调用方另以目标测试验证（未入仓）：`test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py` 全过，
  仅 `TestJsonDepthGuard` 两项失败与基线一致（httpx 版本口径，
  改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `require_int` 拒绝 bool：bool 是 int 的子类，原实现显式排除。
- `coerce_int` 对 str 直接用 `int(v)`：接受首尾空白与正负号，
  不做额外清洗；`int()` 抛 ValueError 时转为本机错误。
- `coerce_bool` 即 `bool(v)`，不做字符串 "true"/"false" 特判。
- `value_bytes` 对 int 取 `max(1, abs(v).bit_length() // 8)`：
  0 计 1 字节，256 计 1 字节，65536 计 2 字节；list/dict 走
  `json.dumps` 计 utf-8 长度，序列化失败计 0；其余类型计 0。
- `div_int` / `mod_int` 用 Python 地板语义，除数为 0 报错。
- `bit_shift` 的位移上限由调用方以 `max_shift_bits` 传入，
  本机不硬编码 `MAX_VALUE_BYTES * 8`；负位移表示右移。
- 时间/随机原语（`now_unix` / `now_iso` / `random_int`）、
  正则子进程原语与 AES 原语（cryptography）不在纯核心内：
  前两者非确定性，后两者超出仅标准库边界，仍留在 `ott_dsl.py`。
- 本机错误 `DslValueError` 与对外 `DslError` 是两类：
  只有经求值器转换后才对外；直接调用纯函数应断言
  `DslValueError`，不得把两类混为一谈。
