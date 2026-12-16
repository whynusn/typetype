# ADR-052: OTT SDK 抽取第三十一批——屏蔽 content_hash 集纯核心（Phase 3b-part31）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-051（authority 元信息查询）落地后，
`integration/ott_federation_provider.py` 的 `OttFederationProvider`
里仍剩一段三处共用的纯计算：屏蔽 content_hash 集过滤——
`_finalize`（终态过滤）、`get_entry` 与 `get_segment`（屏蔽条目
视为不存在）都先调 `_blocked_content_hashes()` 再比对。过滤
口径散落在 provider 方法里，且三处调用点必须保持一致，符合
ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `blocked_content_hashes(raw)`
  （`_blocked_content_hashes` 过滤段原样上移）：配置值非 list
  时返回空集；只收非空字符串（空串与非字符串一律丢弃），
  重复值经 set 去重。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_blocked_content_hashes()` 只剩 `getattr` 配置值读取，过滤
  转发给 ott_sdk；`_finalize` / `get_entry` / `get_segment`
  的调用点与比对逻辑零改动。
- `tests/test_ott_sdk_federation_blocked_hashes.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：非 list 回空集、
  非空字符串过滤与重复去重、入参不被改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 配置值非 list（含 None / 字符串 / dict / 数字）一律为空集，
  不按可迭代展开——字符串按字符展开会误把单个 hash 拆碎。
- 空串不入集：`"" in blocked` 在原口径下为 False，缺失
  content_hash 的条目（`e.get("content_hash")` 为 None）同样
  不被误屏蔽。
- `True` 等非字符串值不入集：`isinstance(True, str)` 为 False，
  不与字符串 `"True"` 混淆。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_blocked_hashes.py` +
  `tests/test_ott_sdk_federation_authority_meta.py` +
  `tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_rule_federation.py`，56 项通过
  （其中新文件 3 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  33 failed、1188 passed、4 skipped、14 errors；与 part30 基线
  （`hidden_files/full_run_part30.txt`，25 failed、1460 passed、4 skipped）
  逐项比对：原 25 项失败一项不少、一项不多；新增 8 项失败与 14 项
  收集错误经逐项核查均为缺 `libEGL.so.1` 的环境性失败
  （`hidden_files/qtlibs/` 断链、apt 更新超时未恢复系统库，Qt 懒导入
  处抛 ImportError），与本批代码无关，故不带红——本批改动文件
  均不引 Qt。
- ruff：新文件与改动模块 `ruff check` 仅 1 项既有 E402
  为 part15 旧代码，与本批无关；`ruff format --check` 全过。
