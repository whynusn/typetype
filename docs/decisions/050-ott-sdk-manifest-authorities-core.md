# ADR-050: OTT SDK 抽取第二十九批——manifest 源 authority 收集纯核心（Phase 3b-part29）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-049（联邦订阅归属注入）落地后，
`integration/ott_federation_provider.py` 的 `list_repos` 里仍剩一段
不碰网络、不碰客户端状态的纯计算：按 manifest 的 `sources` 顺序
收集各源的 authority，供 UI 订阅管理摘要展示。与此同时，
rule authority 的拼装口径（`rule:{repo_id}:{rule_id}`，repo_id 为空
回退 `rule:{rule_id}`）在 `_build_rule_client`、`_RuleClient` 构造
回退与 `list_repos` 三处重复出现，口径一致但散落，符合 ott_sdk
收敛口径。

## 决策

- `ott_sdk/federation.py` 新增 `rule_authority(repo_id, rule_id)`
  （三处拼装口径原样上移，判定逻辑与返回形状零改动）。
- `ott_sdk/federation.py` 新增 `manifest_source_authorities(manifest)`
  （`list_repos` 收集循环原样上移）：
  - manifest 为空（None / `{}`）时返回 `[]`。
  - ott-instance 只收非空 `authority`；ott-rule 只收非空 `rule_id`
    （经 `rule_authority` 拼装，repo_id 取 manifest 的 `repo_id`）。
  - ott-script 按 URL 指纹（`ott_sdk.normalize._script_authority`，
    空 URL 时回退 `"script"`）；ott-bridge 按 endpoint 指纹
    （`ott_sdk.normalize._bridge_authority`，空 endpoint 时回退
    `"bridge"`）；未知类型跳过；顺序与 `sources` 一致。
- `integration/ott_federation_provider.py` 改为薄壳：
  `list_repos` 只剩 manifest 读取，收集转发给
  `manifest_source_authorities`；`_build_rule_client` 与
  `_RuleClient` 构造回退改用 `rule_authority`。
- `tests/test_ott_sdk_federation_manifest_authorities.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：空 manifest、混合四类源
  顺序与口径（含空值回退与未知类型跳过）、无 repo_id 时 rule 回退。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- ott-script / ott-bridge 的空值回退是字面 `"script"` / `"bridge"`，
  不是跳过：与 ott-instance 空 authority 跳过、ott-rule 空 rule_id
  跳过的口径不同，不得“统一”为跳过。
- ott-instance 空 authority 跳过、ott-rule 空 rule_id 跳过：不得
  把空值也收进列表。
- 调用方传入的 manifest 须为已校验的 dict（与原 `list_repos`
  调用点一致）；sources 元素按 dict 计。
- `_script_authority` / `_bridge_authority` 仍由
  `integration/ott_normalization.py` 重导出供 `_ScriptClient` /
  `_BridgeClient` / `_build_script_client` / `_build_bridge_client`
  使用，本批不改动这些客户端构造路径。

## 验证

- 目标测试：`tests/test_ott_sdk_federation_manifest_authorities.py` +
  `tests/test_ott_sdk_federation_repo_meta.py` +
  `tests/test_ott_sdk_federation_entries.py` +
  `tests/test_ott_sdk_federation.py` +
  `tests/test_ott_sdk_normalize.py`，38 项通过
  （其中新文件 4 项）。
- 全量（仅排除 `tests/ui_probe`）：见提交信息；失败集与 part28 基线
  （`hidden_files/full_run_part28.txt`）逐项比对，无新增失败。
- ruff：新文件与改动模块 `ruff check` 全过（整文件 1 项既有 E402
  为 part15 旧代码，与本批无关）、`ruff format --check` 全过。
