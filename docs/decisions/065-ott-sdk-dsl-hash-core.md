# ADR-065: OTT SDK 抽取第四十四批——DSL 哈希与异或原语纯核心（Phase 3b-part44）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里哈希原语（`_p_md5`、`_p_sha1`、
`_p_sha256`、`_p_hmac_sha256`）与按字节异或原语（`_p_xor`）
只做确定性纯计算，不碰时间、随机、子进程、网络与
cryptography，符合 ott_sdk 收敛口径；抽成纯函数后，
“DSL 里如何算摘要、如何逐字节异或”口径由一处承载，
不再散落在 45 原语的各自实现里。

## 决策

- `ott_sdk/dsl_hash.py` 新增纯核心：`md5/sha1/sha256`、
  `hmac_sha256`、`xor`，统一抛 `DslValueError`（复用
  `ott_sdk.dsl_value` 的错误类型与 `require_bytes` 守卫）。
- `integration/ott_dsl.py` 改为薄壳：导入公开名并以模块级赋值
  保留旧私有名字（`_p_md5` 等），原语表 `PRIMITIVES`
  装配不变；求值器 `_evaluate` 的 `except Exception → DslError`
  转换保持不变，故 DSL 对外错误身份仍是 `DslError`，解释器与
  测试不受影响；`hashlib` 与 `hmac` 导入随抽取删除。
- `tests/test_ott_sdk_dsl_hash.py` 新增纯函数测试
  （不引解释器、不做子进程/网络）：摘要与标准库逐项一致、
  hmac key/msg 顺序不可互换、xor 按 zip 截断、严格 bytes 守卫。
- 调用方另以目标测试验证（未入仓）：`test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py` 全过，
  仅 `TestJsonDepthGuard` 两项失败与基线一致（httpx 版本口径，
  改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 全部输入均严格 bytes 守卫：str 等非 bytes 输入报错，
  不走宽松归一化。
- 哈希输出均为小写 hexdigest 字符串，不返回原始摘要字节。
- `hmac_sha256` 首参为 key、次参为 msg，顺序不得互换。
- `xor` 按 zip 截断：结果长度等于两输入中较短者，超长部分
  直接丢弃，不补零、不循环密钥。
- 本机错误 `DslValueError` 与对外 `DslError` 是两类：
  只有经求值器转换后才对外；直接调用纯函数应断言
  `DslValueError`，不得把两类混为一谈。
- 时间/随机原语（`now_unix` / `now_iso` / `random_int`）、
  正则子进程原语、AES 原语与容器/URL 拼装原语
  不在本批内：前两者非确定性，正则超出纯函数边界，
  后两者留待后续批次。
