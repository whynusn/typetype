# ADR-055: OTT SDK 抽取第三十四批——订阅摘要组装纯核心（Phase 3b-part34）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-054（预览摘要组装）落地后，
`integration/ott_federation_provider.py` 的 `OttFederationProvider`
里 `list_repos` 仍剩一段纯计算：把单个订阅源（repo 字段 +
已拉取的 manifest）拼成 UI 订阅管理用的摘要 dict（三分支：
禁用 / 不兼容 / 正常，含 authority 收集、instance_count 计数与
unsupported_sources 口径）。该组装不碰网络与缓存，只做 dict
字段读取、计数与不兼容原因判定，符合 ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `repo_summary(url, enabled,
  trust_state, added_at, manifest)`（`list_repos` 的逐订阅组装
  原样上移）：disabled 分支不读 manifest（调用方须在 enabled
  为 False 时传 manifest=None，与原“禁用订阅零网络”一致）；
  启用订阅先算不兼容原因（manifest 为空时原因恒为 None）；
  manifest 非空且不兼容 → 不兼容分支；其余走正常分支
  （loaded 标志 manifest 是否非空、拉取失败时 error 为
  “加载失败”）。
- `integration/ott_federation_provider.py` 改为薄壳：
  `list_repos` 只剩订阅遍历、空 url 跳过与 manifest 拉取
  （disabled 订阅不拉取），摘要各一行转发给 ott_sdk；其余
  字段与分支键集零改动。
- `tests/test_ott_sdk_federation_repo_summary.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：禁用分支（传入
  manifest 亦忽略）、不兼容分支键集、正常分支字段与计数口径、
  拉取失败分支、字段缺省与入参不被改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 不兼容分支的键集与原分支一致：不含 maintainer / license /
  updated_at / unsupported_sources 键，调用方如需这些字段须
  自行补缺省，不得在本函数内“补全”。
- unsupported_sources 只收非 generic-http 的 ott-bridge 源，
  取 `label or bridge_kind or ""` 回退，空值源计为空串
  （原列表推导口径保留，不做过滤）。
- 本函数不处理空 url 订阅的跳过：调用方仍须在遍历时跳过
  空 url，与原 `list_repos` 的循环划分一致。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_repo_summary.py` +
  `tests/test_ott_sdk_federation_preview_summary.py` +
  `tests/test_ott_sdk_federation_preview_refs.py` +
  `tests/test_ott_sdk_federation_blocked_hashes.py` +
  `tests/test_ott_sdk_federation_authority_meta.py` +
  `tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_rule_federation.py` +
  `tests/test_ott_bridge_federation.py` +
  `tests/test_ott_requires.py` +
  `tests/test_ott_default_enabled.py`，93 项通过
  （其中新文件 5 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  25 failed、1475 passed、4 skipped；与 part33 基线
  （`hidden_files/full_run_part33.txt`，25 failed、1470 passed、
  4 skipped）逐项比对：失败 ID 集完全一致，新增失败为零，
  passed 增量即本批 5 项新测试；剩余 25 项既有失败
  （builtin_default_source / container_adapters /
  ott_rule_interpreter JSON 深度守卫 / update_checker）与基线一致，
  故不带红。
- ruff：改动模块与新文件 `ruff check` 与 part33 基线一致
  （provider 文件 13 项既有问题、federation 文件 1 项既有 E402，
  均为旧代码，与本批无关，无新增）；
  `ruff format --check`（改动文件）全过。
