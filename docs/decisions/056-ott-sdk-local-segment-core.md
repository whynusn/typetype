# ADR-056: OTT SDK 抽取第三十五批——本地分段切片纯核心（Phase 3b-part35）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-055（订阅摘要组装）落地后，
`integration/ott_federation_provider.py` 的 `_SourceClientBase`
里 `get_segment` 仍剩一段纯计算：对已取到的全文按字符数做
本地分段切片，拼成分段 dict（含分段内容哈希与全文字符数）。
该切片不碰网络、缓存与客户端状态，只做字符串切片、长度
计数与 sha256，符合 ott_sdk 收敛口径；rule / script / bridge
三类客户端共用同一实现，抽出后三者行为仍由同一纯函数保证。

## 决策

- `ott_sdk/federation.py` 新增 `slice_local_segment(content,
  entry_id, revision_id, segment_index, segment_size=1000)`
  （`_SourceClientBase.get_segment` 的切片段原样上移）：
  segment_size 小于 1 按 1 计、start 按
  `(segment_index - 1) * segment_size` 计、char_count /
  start_char / end_char 按 Python 字符数计、分段哈希为分段
  内容 UTF-8 sha256（带 `sha256:` 前缀）、total_chars 为全文
  字符数；空内容或切片为空时返回 None。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_SourceClientBase.get_segment` 只剩按 entry_id 取条目
  （空条目返回 None）与 content 字段读取，切片一行转发给
  ott_sdk；其余字段与返回形状零改动。
- `tests/test_ott_sdk_federation_local_segment.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：首段 / 中段 /
  末段残段、越界返回 None、空内容返回 None、segment_size
  小于 1 按 1 计、中文按字符数计、分段哈希与 total_chars。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `segment_index` 不做下限校验：小于等于 1 以外的取值按
  Python 切片原语义走（可能切出空分段并返回 None）。
- 入参 `content` 非空但非字符串时不做类型归一化，与原
  调用点（`entry.get("content", "")` 的返回值）口径一致。
- 本函数与 `ott_sdk/client.py` 的 `build_static_segment` 不同：
  后者接收已切好的分段文本且不含 `total_chars`；本函数接收
  全文并在内部切片、返回含 `total_chars` 的分段 dict，两者
  不得互相替代。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_local_segment.py` +
  `tests/test_ott_sdk_federation_repo_summary.py` +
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
  `tests/test_ott_default_enabled.py`，99 项通过
  （其中新文件 6 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  25 failed、1481 passed、4 skipped；与 part34 基线
  （`hidden_files/full_run_part34.txt`，25 failed、1475 passed、
  4 skipped）逐项比对：失败 ID 集完全一致，新增失败为零，
  passed 增量即本批 6 项新测试；剩余 25 项既有失败
  （builtin_default_source / container_adapters /
  ott_rule_interpreter JSON 深度守卫 / update_checker）与基线一致，
  故不带红。
- ruff：改动模块与新文件 `ruff check` 与 part34 基线一致
  （provider 文件 13 项既有问题、federation 文件 1 项既有 E402、
  新测试文件 0 项，均为旧代码或零新增，与本批无关）；
  `ruff format --check`（改动文件）全过。
