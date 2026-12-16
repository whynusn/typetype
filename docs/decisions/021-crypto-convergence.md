# ADR-021: 加密双库收敛——第一方代码统一用 cryptography（Phase 3c）

<!-- 状态: accepted | 决策日期: 2026-10-24 | 最后验证: 2026-10-24 -->

## 背景

Phase 1 推迟项：typetype 同时依赖 pycryptodome（Crypto）与 cryptography。
核查结果：

- Ed25519 信任层（ott_repo_manifest、update_checker、release 工具
  gen_version_manifest）早已全部使用 cryptography，无需动。
- AES 分裂两处：DSL 原语 aes_cbc_encrypt/decrypt（脚本面 API，
  ott_dsl.py）用 Crypto；security/crypt.py（AES-CBC + 硬编码 KEY/IV）
  用 Crypto，且全仓唯一引用者是它自己的测试——生产死代码。

## 决策

- DSL AES 原语迁移至 cryptography（Cipher/AES/CBC），语义逐字节不变：
  16 字节 key/iv 校验、加密端恒补一整块零填充、解密端 rstrip \x00；
  AES-CBC 是确定性标准算法，脚本输出字节不变，DSL 往返测试全绿。
- 删除 security/crypt.py 及其测试 test_crypt.py：死代码 + 硬编码密钥，
  留着是负债不是资产。secure_storage（Fernet/PBKDF2）不受影响。
- pycryptodome 依赖保留，理由唯一且明确：ott-script 沙箱白名单
  （ott_script_runner / ott_script_client）允许第三方脚本 import Crypto，
  删依赖会断已发布脚本的兼容。白名单本身不变，不新增 cryptography
  进沙箱（第一方代码不需要，沙箱面能少则少）。

## 结果

- src/ 再无 `from Crypto` 导入；第一方代码单一加密库 cryptography。
- 全量 1235 passed（较前少 12 条，恰为删除的 test_crypt.py 用例数），
  失败集与基线逐项一致。
- 后续若沙箱脚本生态迁移完毕，可再评估移除 pycryptodome；届时需
  协议 2.0 变更通告，不在本决策内。
