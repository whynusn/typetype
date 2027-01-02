# ADR-051: OTT SDK 抽取第三十批——authority 元信息查询纯核心（Phase 3b-part30）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-050（manifest 源 authority 收集）落地后，
`integration/ott_federation_provider.py` 的 `OttFederationProvider`
里仍剩三段不碰网络、不碰客户端状态的纯计算：按 repo_id 过滤
authority（供 repo 级刷新/清理快照）、authority → 所属订阅 url
映射（供快照目录清理与订阅管理）、订阅 url → repo_id 反查
（供删除订阅时定位快照归属）。三者都只读随 clients 缓存一起
重建的 `_authority_meta` 快照，判定逻辑与返回形状散落在三个
方法里，符合 ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `authorities_of_repo(authority_meta, repo_id)`
  （`authorities_of_repo` 过滤段原样上移）：按 meta 的 `repo_id`
  字段过滤，顺序与 meta 一致。
- `ott_sdk/federation.py` 新增 `authority_repo_urls(authority_meta)`
  （映射段原样上移）：`repo_url` 缺省为空串并经 `str()` 转换。
- `ott_sdk/federation.py` 新增 `repo_id_of_url(authority_meta, url)`
  （反查段原样上移）：首个 `repo_url` 相等的 meta 胜出，匹配
  meta 的 `repo_id` 缺省为空串，无匹配返回 `""`。
- `integration/ott_federation_provider.py` 改为薄壳：三个方法只剩
  `_build_clients()` 调用与快照传入，纯实现转发给 ott_sdk
  （导入用 `_sdk_*` 别名，避免与方法同名混淆）。
- `tests/test_ott_sdk_federation_authority_meta.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：按 repo 过滤与顺序
  不变、映射与缺省空串、首个匹配胜出与无匹配回退。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `authorities_of_repo` 中 meta 缺 `repo_id` 键时按 `None` 计，
  与任何传入 repo_id（包括空串）都不等，不会误收。
- `authority_repo_urls` 的 `str()` 转换保留原口径：非字符串的
  `repo_url` 值不抛异常，按字符串化结果返回。
- `repo_id_of_url` 只取首个匹配，不收集全部；同 url 挂多个
  authority 时归属以后构建者为准的旧行为不变（`_authority_meta`
  本身已按首构建者保留，见 `_build_clients` 的 setdefault）。
- 客户端构建与缓存失效仍在调用方：纯函数不保证传入快照新鲜，
  调用方须先 `_build_clients()`。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_authority_meta.py` +
  `tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_rule_federation.py`，53 项通过
  （其中新文件 3 项）。
- 全量（仅排除 `tests/ui_probe`）：见提交信息；失败集与 part29 基线
  （`hidden_files/full_run_part29.txt`）逐项比对，无新增失败。
- ruff：新文件与改动模块 `ruff check` 全过（整文件 1 项既有 E402
  为 part15 旧代码，与本批无关）、`ruff format --check` 全过。
