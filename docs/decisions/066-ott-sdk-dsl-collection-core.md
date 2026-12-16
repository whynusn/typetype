# ADR-066: OTT SDK 抽取第四十五批——DSL 容器与 URL 拼装原语纯核心（Phase 3b-part45）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_dsl.py` 里容器原语（`_p_dict_get`、
`_p_list_get`、`_p_list_len`、`_p_list_join`）与 URL 拼装原语
（`_p_url_join`、`_p_url_query`）只做确定性纯计算，不碰
时间、随机、子进程、网络与 cryptography，符合 ott_sdk
收敛口径；抽成纯函数后，“DSL 里如何取容器值、如何拼
URL”口径由一处承载，不再散落在 45 原语的各自实现里。

## 决策

- `ott_sdk/dsl_collection.py` 新增纯核心：`dict_get` /
  `list_get` / `list_len` / `list_join` / `url_join` /
  `url_query`，统一抛 `DslValueError`（复用
  `ott_sdk.dsl_value` 的错误类型与 `require_str` /
  `require_int` 守卫；dict/list 严格守卫为本模块私有
  `_require_dict` / `_require_list`，不扩 dsl_value 的
  公开面）。
- `integration/ott_dsl.py` 改为薄壳：导入公开名并以模块级赋值
  保留旧私有名字（`_p_dict_get` 等），原语表 `PRIMITIVES`
  装配不变；求值器 `_evaluate` 的 `except Exception → DslError`
  转换保持不变，故 DSL 对外错误身份仍是 `DslError`，解释器与
  测试不受影响；`urllib.parse` 导入随抽取删除（只剩
  `url_encode` / `url_decode` 的编解码口径仍在 dsl_encode 内）。
- `tests/test_ott_sdk_dsl_collection.py` 新增纯函数测试
  （不引解释器、不做子进程/网络）：缺省值直通、越界与
  负下标口径、拼接项严格 str、urljoin 原口径、查询多值
  取首个与空值返回空串、严格守卫。
- 调用方另以目标测试验证（未入仓）：`test_ott_dsl.py` /
  `test_ott_dsl_security.py` / `test_ott_rule_interpreter.py` 全过，
  仅 `TestJsonDepthGuard` 两项失败与基线一致（httpx 版本口径，
  改动前已存在）。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 容器与键/下标均严格守卫：dict 非 dict、list 非 list、
  键非 str、下标非 int（含 bool）均报错。
- `dict_get` 缺键返回调用方传入的 default（缺省 None），
  有键取 None 时不回退缺省值。
- `list_get` 下标 < 0 或 >= len 返回 default，不走 Python
  负下标语义。
- `list_join` 每一项均须为严格 str，非 str 项报错，不走
  宽松 coerce_str。
- `url_join` 即 `urljoin` 原口径；`url_query` 同名多值取
  首个，键不存在或值为空（parse_qs 默认丢弃空值）时
  返回空串。
- 本机错误 `DslValueError` 与对外 `DslError` 是两类：
  只有经求值器转换后才对外；直接调用纯函数应断言
  `DslValueError`，不得把两类混为一谈。
- 时间/随机原语（`now_unix` / `now_iso` / `random_int`）、
  正则子进程原语、AES 原语不在本批内：前两者非确定性，
  正则超出纯函数边界，AES 依赖 cryptography，留待后续批次。
