# ADR-600: secure_storage.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`secure_storage.py` 剩余单点盲区目标测试收口（`tests/test_adr600_src_gaps.py` 新增 15 则）；生产代码零改动；QML 一字未动
> 前置：ADR-599（其“下轮候选”点名 secure_storage.py；本轮按 ADR-599 轮全量报告重排，secure_storage.py 以 23 行缺失居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-599 轮）显示 `src/backend/security/secure_storage.py` 66%（74 句 / 23 缺失 / 1 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_secure_storage.py` 6 则 + `test_wenlai_architecture.py` 相关 1 则）只覆盖 keyring 读写异常路与 `delete_jwt` 的 `PasswordDeleteError` 幂等路；`is_available()` 的整块探测逻辑、`save_jwt` 成功路、`delete_jwt` 通用异常路、`save_encrypted_data` 整方法、`load_encrypted_data` 桩从未被驱动。
- 缺口成因（本轮实测确认）：`is_available()` 探测块 34-45 从未进入——既有测试总是在 `_warn_unavailable` 已把 `_unavailable_reason` 置为非 None 之后才调 `unavailable_reason()`，`is_available()` 在 32 行短路返回，从不走到探测分支；`save_jwt` 成功路无人调（既有测试只调失败路）；`save_encrypted_data`/`load_encrypted_data` 在全仓无任何调用方测试。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`SecureStorage` 只依赖 `keyring` / `cryptography` / `pathlib` / `json`，keyring 三函数（`get_keyring`/`set_password`/`get_password`/`delete_password`）全部以 monkeypatch 注入，无真实密钥环、无真实网络、无 Qt 调用、无平台分支；加密落盘以 `tmp_path` 真实文件系统驱动，解密用独立派生的同一参数 KDF 校验，不改生产代码。定向覆盖跑（仅本文件 + 相关测试）复现了与全量报告完全一致的缺失清单（23 行），无报告外追加行。
- 本轮缺口逐项（ADR-599 轮全量报告），按函数分组：
- `is_available`：34-45（探测整块：`get_keyring` 抛错 / fail 后端 / 可用后端三路 + 已探测缓存）。
- `save_jwt`：79（成功返回 True）。
- `delete_jwt`：98-100（通用异常路）。
- `save_encrypted_data`：106-125（整方法：PBKDF2 派生 + Fernet 加密 + 建父目录 + 落盘）。
- `load_encrypted_data`：131（桩 `pass`）。
- 1 条未走完弧是 32 行 `if _unavailable_reason is not None` 的未走假值侧（从未在原因为空时进入探测）；41 行 `isinstance` 分支的两侧随 A2/A3 一并闭合。
- 另补四条报告未列为缺失、但分支未锁死的行为：`get_jwt` 成功取值（C1）、`_warn_unavailable` 首次原因胜出（G1）、`unavailable_reason()` 可用时返回 None（H1）、探测只跑一次（A6，锁 `_probed` 缓存）。

## 决定

1. **新测试 `tests/test_adr600_src_gaps.py` +15 则**，分 8 组：
- A `is_available` 探测 ×7：get_keyring 抛错（A1，38-39）、fail 后端（A2，41-44）、可用后端（A3，41 假值侧、45）、原因已缓存且已探测（A4，32-33）、已探测且可用（A5，34 假值侧）、探测只跑一次（A6，锁 `_probed` 缓存）、原因已缓存但未探测（A7，32 假值侧——P01 修正后追加，见决策记录）。
- B `save_jwt` 成功 ×1：记录三元组、返回 True（B1，79；服务名断言写死 `"TypeType"` 字面量，见决策记录）。
- C `get_jwt` 成功 ×1：返回值与调用参数（C1；服务名断言同款写死字面量）。
- D `delete_jwt` 通用异常 ×1：RuntimeError 返回 False、原因被记录（D1，98-100）。
- E `save_encrypted_data` ×2：嵌套父目录自动创建、落盘非明文、独立派生同参数 KDF 解密后与原文一致（E1，106-125）；空 dict 同款往返（E2）。
- F `load_encrypted_data` 桩 ×1：返回 None（F1，131，锁当前桩行为）。
- G `_warn_unavailable` 首次胜出 ×1：先 RuntimeError 再 ValueError，原因仍为首次（G1，55 假值侧）。
- H `unavailable_reason` 可用 ×1：可用后端时返回 None（H1）。
2. **测试夹具**：autouse fixture 每则前后复位 `_probed`/`_unavailable_reason`（类属性跨测试共享，必须复位）；keyring 四函数按需 monkeypatch；加密校验在测试内独立派生同一参数 KDF（固定盐 `b"fixed_salt_should_be_random"`、480000 次），不调用生产派生路径。
3. **覆盖率**：`secure_storage.py` 66%→100%（74 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 15 passed（0.85s）；定向覆盖跑实测 0 缺失、0 未走完弧，与全量报告一致，无报告外追加行。
- ruff check 与 format --check 全仓通过（目标测试文件经一次 format 整理；870→871 文件）。
- 变异探针 `hidden_files/probe_adr600_src_gaps.py`：25 个，抓获 25，预期无操作 0，问题 0（日志 `hidden_files/probe_adr600_src_gaps.log`）。首轮 21/25：P01 漏网、P23 漏网、P07/P09 锚点计数 2 跳过；修正后复跑 25/25 均为 exit=1 行为级抓获；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，679.67s）：10483 passed / 0 failed / 1 warning（上轮 10468 passed / 0 failed；总数 10483 = 10468 + 15 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：secure_storage.py 66%→100%（23→0 缺失、1→0 未走完弧）；src/ 整体 99%（177→154 缺失、64→63 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-597/598/599 轮相同）。

## 已知局限

- 各测试只锁 `secure_storage.py` 的分支逻辑，不覆盖真实密钥环后端（macOS Keychain / Windows Credential / Linux SecretService）、真实磁盘故障（只读挂载、磁盘满）与 `load_encrypted_data` 的真实解密路径（桩尚未实现）。
- `save_encrypted_data` 用固定盐 `b"fixed_salt_should_be_random"`（源码自带“生产环境用随机盐”注释）：同密码同明文每次派生同一密钥，是真实安全弱点；本轮只加测试、不改生产代码，改盐涉及已落盘数据的兼容（旧文件无法用新盐解密），需单独决策，不在本轮口径内。
- `load_encrypted_data` 仍是 `pass` 桩：本轮只锁“返回 None”的当前行为；实现解密是后续功能工作，不在本轮口径内。
- 加密测试每次调用触发两次 PBKDF2 派生（生产 1 次 + 测试校验 1 次，480000 次迭代），单则约 0.4s，全量影响可忽略。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：api_client.py 21 行、smart_router.py 20 行、file_segment_provider.py 18 行、wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`secure_storage.py` 的 23 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——固定盐与解密桩除外，已记入已知局限。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 相关测试）实测 23 行缺失，与全量报告一致，无报告外追加行；C1/G1/H1/A6 是报告清单之外、人工走查发现的未锁死分支，同样收口。
- 探针锚点须防子串误判（ADR-599 P28 教训的续集）：P07 的 `return SecureStorage._unavailable_reason` 是 45 行 `return ... is None` 的子串，计数为 2 而跳过，修正为锚点带行尾换行；P09 的 12 空格锚点是 16 空格同文本行的子串，计数为 2 而跳过，修正为锚点带上一行换行。
- 原因缓存短路须分 `_probed` 两态（P01 教训）：A4（原因已缓存 + 已探测）测不到 32 行守卫——`_probed=True` 时即使守卫被改成 `if False:` 也会在 34 行跳过探测而同样返回 False；必须追加 A7（原因已缓存 + 未探测），守卫失效时才会真的去探测并触发哨兵报错。
- 断言不得自比被测常量（P23 教训）：B1/C1 若用 `SecureStorage.SERVICE_NAME` 断言，`SERVICE_NAME` 本身被改成 `"X"` 时记录值与期望值同步变 `"X"`，测试照样通过；服务名必须写死 `"TypeType"` 字面量。
- 索引 `--apply` 必须在全量跑之前完成（ADR-598 教训）：先写 ADR 文档、跑 `--apply`，再启全量。
