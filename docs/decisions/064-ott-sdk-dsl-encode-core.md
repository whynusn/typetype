# ADR-064: OTT SDK 抽取第四十三批——DSL 编解码原语纯核心（Phase 3b-part43）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里编解码原语（`_p_base64_*`、`_p_url_*`、
`_p_hex_*`、`_p_utf8_*`、`_p_json_*`、`_p_concat`）只做确定性纯计算，
不碰时间、随机、子进程、网络与 cryptography，符合 ott_sdk 收敛口径；
抽成纯函数后，“DSL 里字符串/字节如何互转”口径由一处承载，不再
散落在 45 原语的各自实现里。

## 决策

- `ott_sdk/dsl_encode.py` 新增纯核心：`base64_encode/base64_decode`、
  `url_encode/url_decode`、`hex_encode/hex_decode`、
  `utf8_encode/utf8_decode`、`json_encode/json_decode`、`concat`，
  统一抛 `DslValueError`（复用 `ott_sdk.dsl_value` 的错误类型）。
- `integration/ott_dsl.py` 改为薄壳：导入公开名并以模块级赋值
  保留旧私有名字（`_p_base64_encode` 等），原语表 `PRIMITIVES`
  装配不变；求值器 `_evaluate` 的 `except Exception → DslError`
  转换保持不变，故 DSL 对外错误身份仍是 `DslError`，解释器与
  测试不受影响；`base64` 与 `quote/unquote` 导入随抽取删除。
- `tests/test_ott_sdk_dsl_encode.py` 新增纯函数测试
  （不引解释器、不做子进程/网络）：往返编解码、严格守卫、
  填充/奇长/非法字符/非法字节/非法 JSON 报错、URL 保留字符
  亦编码、JSON 中文不转义。
- 调用方另以目标测试验证（未入仓）：`test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py` 全过，
  仅 `TestJsonDepthGuard` 两项失败与基线一致（httpx 版本口径，
  改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 全部守卫均严格：base64/hex 编码只接受 bytes，url/utf8 编码、
  解码输入与 concat 两参只接受 str，不走宽松归一化。
- `base64_decode` 沿用 `base64.b64decode` 默认口径（不设
  `validate=True`）：非法字符被丢弃而非报错，填充错误才报错。
- `url_encode` 用 `quote(..., safe="")`：斜杠等保留字符亦编码。
- `json_encode` 用 `json.dumps(..., ensure_ascii=False)`：
  中文不转义为 `\uXXXX`。
- `utf8_decode` 严格解码：非法字节序列报错，不做 replace 容错。
- 本机错误 `DslValueError` 与对外 `DslError` 是两类：
  只有经求值器转换后才对外；直接调用纯函数应断言
  `DslValueError`，不得把两类混为一谈。
- 时间/随机原语（`now_unix` / `now_iso` / `random_int`）、
  正则子进程原语、哈希/AES/XOR 原语与容器/URL 拼装原语
  不在本批内：前两者非确定性，正则超出纯函数边界，
  后两者留待后续批次。
