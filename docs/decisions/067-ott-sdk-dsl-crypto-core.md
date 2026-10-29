# ADR-067: OTT SDK 抽取第四十六批——DSL AES-CBC 原语纯核心（Phase 3b-part46）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里 AES-CBC 原语（`_p_aes_cbc_encrypt`、
`_p_aes_cbc_decrypt`）与零填充辅助（`_zero_pad`）只做确定性纯计算，
不碰时间、随机、子进程与网络，符合 ott_sdk 收敛口径；抽成纯函数后，
“DSL 里如何做 AES-CBC”口径由一处承载，不再散落在求值器文件里。
此前 ADR-066 把 AES 列为“留待后续批次”，原因是它依赖 cryptography
而非标准库——本批正面处理这一点：新模块明确允许 cryptography
（Phase 3c 加密收敛口径，第一方代码统一用该库；manifest.py 的
Ed25519 验签已有同样先例），而不把“仅标准库”口径硬套到它头上。

## 决策

- `ott_sdk/dsl_crypto.py` 新增纯核心：`aes_cbc_encrypt` /
  `aes_cbc_decrypt`，统一抛 `DslValueError`（复用
  `ott_sdk.dsl_value` 的错误类型与 `require_bytes` 守卫；
  解密时 cryptography 的长度类抛错统一转为 `DslValueError`）。
- `integration/ott_dsl.py` 改为薄壳：导入公开名并以模块级赋值
  保留旧私有名字（`_p_aes_cbc_encrypt` / `_p_aes_cbc_decrypt`），
  原语表 `PRIMITIVES` 装配不变；`cryptography` 导入随抽取删除。
  原实现 key/iv 长度非法时抛 `DslError`，本机抛 `DslValueError`，
  但经求值器 `_evaluate` 的 `except Exception → DslError` 转换后，
  DSL 对外错误身份仍是 `DslError`，解释器与测试不受影响。
- `tests/test_ott_sdk_dsl_crypto.py` 新增纯函数测试
  （不引解释器、不做子进程/网络）：往返与确定性、零填充块边界
  （12 字节 → 16 字节密文、16 字节 → 32 字节密文、空明文）、
  尾部零字节往返丢失、key/iv 长度与严格 bytes 守卫、非 16 倍数
  解密输入报错。
- 调用方另以目标测试验证（未入仓）：`test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py` 共
  142 过，仅 `TestJsonDepthGuard` 两项失败与基线一致（httpx 版本口径，
  改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- key 与 iv 长度均须恰为 16 字节（AES-128），不接受 24/32 字节
  密钥，不做密钥派生。
- 填充为零填充（ZeroPadding），不是 PKCS#7：加密时补 `\x00`
  至 16 的倍数，恰为倍数时仍追加一整块零字节。
- 解密剥离全部尾部 `\x00`：明文尾部原有的零字节在往返后丢失，
  这是原实现口径，不“修正”为 PKCS#7。
- 时间/随机原语（`now_unix` / `now_iso` / `random_int`）与正则
  子进程原语仍不在本批内：前两者非确定性，正则超出纯函数边界，
  仍留在调用方；至此 DSL 45 原语中仅剩这三类未抽。
