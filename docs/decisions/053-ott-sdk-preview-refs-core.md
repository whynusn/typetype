# ADR-053: OTT SDK 抽取第三十二批——预览 repository-ref 提取纯核心（Phase 3b-part32）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-052（屏蔽 content_hash 集）落地后，
`integration/ott_federation_provider.py` 的 `OttFederationProvider`
里仍剩一段纯计算：`preview_manifest`（「添加订阅」弹窗的
directory 预览）从 manifest sources 里挑 `repository-ref`
类型源、拼 url / label / tags 摘要。该推导不碰网络与缓存，
只做 dict / 字符串 / 列表运算，符合 ott_sdk 收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `preview_repository_refs(manifest)`
  （`preview_manifest` 的 refs 推导原样上移）：只收
  `type == "repository-ref"` 的 dict 源；`url` 经 `str()` 转换
  （缺省空串），`label` 为空时回退 url，`tags` 按原
  `list(s.get("tags", []) or [])` 口径（None 与空值均为空 list）。
- `integration/ott_federation_provider.py` 改为薄壳：
  `preview_manifest` 只剩 URL 清洗、manifest 拉取与预览摘要
  组装，refs 一行转发给 ott_sdk；其余摘要字段零改动。
- `tests/test_ott_sdk_federation_preview_refs.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：类型过滤、
  label 回退、tags 口径、空 manifest / 非 list sources 容错、
  入参不被改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `label` 回退用 `or` 语义：空串 label 回退 url，与原
  `str(s.get("label", "") or s.get("url", ""))` 一致。
- `tags` 字符串按字符展开的原口径保留：调用方传入的
  manifest 须为已校验的 dict（与原调用点一致），纯函数不
  替校验层收紧类型。
- 唯一收紧处：manifest 为空或 sources 非 list 时返回 [] 而
  不是原地抛错——原调用点 sources 恒为校验后的 list，此
  分支仅为纯函数容错，不改变任何合法输入的结果。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_preview_refs.py` +
  `tests/test_ott_sdk_federation_blocked_hashes.py` +
  `tests/test_ott_sdk_federation_authority_meta.py` +
  `tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_rule_federation.py`，60 项通过
  （其中新文件 4 项）。
- 全量（仅排除 `tests/ui_probe`，因 pytest-qt 插件本身在缺 libEGL
  时 configure 失败，故加 `-p no:pytest-qt --continue-on-collection-errors`）：
  33 failed、1192 passed、4 skipped、14 errors；与 part31 基线
  （`hidden_files/full_run_part31.txt`，33 failed、1188 passed、
  4 skipped、14 errors）逐项比对：失败与收集错误 ID 集合完全
  一致（passed +4 即本批新测试），新增失败为零；既有失败经核查
  均为缺 `libEGL.so.1` 的环境性失败（qtlibs 断链），与本批无关，
  故不带红——本批改动文件均不引 Qt。
- ruff：新文件与改动模块 `ruff check` 仅 1 项既有 E402
  为 part15 旧代码，与本批无关；`ruff format --check` 全过。
