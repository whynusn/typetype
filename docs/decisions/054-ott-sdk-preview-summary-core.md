# ADR-054: OTT SDK 抽取第三十三批——预览摘要组装纯核心（Phase 3b-part33）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-053（预览 repository-ref 提取）落地后，
`integration/ott_federation_provider.py` 的 `OttFederationProvider`
里 `preview_manifest` 仍剩一段纯计算：把已拉取的 manifest
拼成返回摘要 dict（url / error / type / name / description /
license / maintainer / repo_id / source_count / repositories）。
该组装不碰网络与缓存，只做 dict 字段读取与计数，符合
ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `preview_manifest_summary(manifest, url, repositories)`
  （`preview_manifest` 的返回组装原样上移）：`error` 恒为空串
  （失败路径仍在调用方，调用方须先确认 manifest 非空）；
  `type` 缺省 `"repository"`；`source_count` 只计 dict 源
  （与原 `[s for s in manifest.get("sources", []) if isinstance(s, dict)]`
  口径一致）；`repositories` 按传入原样贴回（通常为
  `preview_repository_refs(manifest)` 的结果）。
- `integration/ott_federation_provider.py` 改为薄壳：
  `preview_manifest` 只剩 URL 清洗与 manifest 拉取，refs 与
  摘要各一行转发给 ott_sdk；其余字段零改动。
- `tests/test_ott_sdk_federation_preview_summary.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：完整字段与
  source_count 口径、字段缺省、入参不被改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `source_count` 的非 dict 源不计口径保留：原调用点 sources
  恒为校验后的 list，此计数仅排除混入的非 dict 元素。
- `maintainer` 缺省为 `{}`（原 `manifest.get("maintainer", {})`），
  不替校验层收紧为 dict 类型检查。
- 本函数不处理 manifest 为空的失败路径：失败摘要
  （带 error 的 dict）仍由调用方在拉取失败时直接返回，
  与原 `preview_manifest` 的分支划分一致。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_preview_summary.py` +
  `tests/test_ott_sdk_federation_preview_refs.py` +
  `tests/test_ott_sdk_federation_blocked_hashes.py` +
  `tests/test_ott_sdk_federation_authority_meta.py` +
  `tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_rule_federation.py`，63 项通过
  （其中新文件 3 项，part32 同口径为 60 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  25 failed、1470 passed、4 skipped、0 errors；与 part32 基线
  （`hidden_files/full_run_part32.txt`，33 failed、1192 passed、
  4 skipped、14 errors）逐项比对：本批失败 ID 集合是基线的
  严格子集，新增失败为零；passed 增量除本批 3 项新测试外，
  其余为本轮环境下此前收集错误的 Qt adapter 测试文件恢复收集
  并通过（本批改动文件均不引 Qt，与该恢复无关）；剩余 25 项
  既有失败（builtin_default_source / container_adapters /
  ott_rule_interpreter JSON 深度守卫 / update_checker）与 part32
  基线中的同名失败一致，故不带红。
- ruff：新文件与改动模块 `ruff check` 仅 1 项既有 E402
  为 part15 旧代码，与本批无关；`ruff format --check`（py 文件）全过。
