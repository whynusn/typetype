# ADR-057: OTT SDK 抽取第三十六批——动态源条目装饰纯核心（Phase 3b-part36）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-056（本地分段切片）落地后，
`integration/ott_federation_provider.py` 里 `_ScriptClient`
与 `_BridgeClient` 的 `list_entries` 末尾仍各剩一段逐字重复
的纯计算：为产出的条目补 `authority` / `_authority` /
`source_label`。该装饰不碰网络、缓存与客户端状态，只做
dict 字段赋值，符合 ott_sdk 收敛口径；两处此前逐字重复，
抽成同一纯函数后脚本源与桥接源的行为仍由同一实现保证，
后续改动不再有两处漂移的风险。

## 决策

- `ott_sdk/federation.py` 新增 `decorate_source_entries(entries,
  authority, label, default_label)`（两处装饰循环原样上移，
  原地修改）：`authority` 与 `_authority` 恒覆盖；
  `source_label` 按 `label or e.get("source_label",
  default_label)` 口径——label 非空时覆盖条目已有值，label
  为空时保留条目已有值、缺失时回退 `default_label`
  （脚本源为 `"脚本源"`、桥接源为 `"桥接源"`）。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_ScriptClient.list_entries` 与 `_BridgeClient.list_entries`
  各剩一行转发；下载、沙箱执行、网络请求与响应归一化
  仍在调用方。
- `tests/test_ott_sdk_federation_source_entries.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：label 覆盖 /
  空 label 保留已有值或回退缺省（脚本源与桥接源各一）、
  authority / `_authority` 恒覆盖、空列表无操作、其余字段
  与顺序不变。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 本函数与 `decorate_entries` 不同：后者仅在条目未声明时
  补写 `authority`，且不写 `source_label`；本函数恒覆盖
  `authority` / `_authority` 并写 `source_label`，两者不得
  互相替代（物化时 `_decorate_with_repo_meta` 仍经
  `decorate_entries` 走“仅未声明时补写”口径，脚本 / 桥接
  预装饰的 authority 因此不会被后者覆盖）。
- 条目按客户端契约均为 dict；本函数不加 `isinstance`
  守卫，与原两处循环的口径一致（非 dict 条目在原实现
  中同样会失败，不在此处静默跳过）。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_source_entries.py` +
  `tests/test_ott_sdk_federation_local_segment.py` +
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
  `tests/test_ott_default_enabled.py`，103 项通过
  （其中新文件 4 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  25 failed、1485 passed、4 skipped；与 part35 基线
  （`hidden_files/full_run_part35.txt`，25 failed、1481 passed、
  4 skipped）逐项比对：失败 ID 集完全一致，新增失败为零，
  passed 增量即本批 4 项新测试；剩余 25 项既有失败
  （builtin_default_source / container_adapters /
  ott_rule_interpreter JSON 深度守卫 / update_checker）与基线一致，
  故不带红。
- ruff：改动模块与新文件 `ruff check` 与 part35 基线一致
  （既有 14 项、仅行号位移，新测试文件 0 项，均为旧代码
  或零新增，与本批无关）；
  `ruff format --check`（改动文件）全过。
