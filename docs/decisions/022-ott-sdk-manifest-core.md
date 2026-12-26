# ADR-022: OTT SDK 抽取首批——manifest 纯核心独立包（Phase 3b-part1）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

路线图 §4–§5 要求把 typetype 的 OTT 客户端能力抽成可独立引用的 SDK，
验收标准是约 50 行第三方 mini-client 可订阅 hub 仓库并拉取条目。
typetype 侧 OTT 实现集中在 11 个 `integration/ott_*.py` 文件（6565 行），
一次性整体搬移风险过高，故按纯度分批绞杀：先抽无依赖的纯核心。

## 决策

- 新增 `src/backend/ott_sdk/` 包，边界：纯 Python，无 Qt、无应用配置、
  无网络、无日志；依赖仅标准库 + cryptography。
- 首批内容 `ott_sdk/manifest.py`（自 `integration/ott_repo_manifest.py`
  原样迁移，未改语义）：
  `repo_cache_key`、`manifest_hash`（canonical JSON sha256）、
  `validate_repo_manifest` 及全部 `_normalize_*` 归一化器，
  以及自 `RepoManifestCache._verify_ed25519_signature` 提升的模块级
  `verify_manifest_signature`（剔除 trust 字段后 canonical 验签，
  格式错误返回 False 不抛异常）。
- 旧模块收敛为薄转发：`integration/ott_repo_manifest.py` 删除纯函数体，
  改为自 SDK 重导出（`__all__` 锁定转发名），`RepoManifestCache` 的
  验签方法委托 SDK；全部既有调用方与测试零改动。
- 迁移教训：原验签方法是 `@staticmethod`，转发时若只换方法体不摘
  装饰器，调用方 `self._verify(...)` 会错位传参并被 `_verify_trust`
  的 try/except 折叠成 `failed`（12 条测试因此红过）——绞杀期凡
  动方法必须同时核对装饰器。

## 不做

- TOFU 状态机（部分在 `config/runtime_config.py` 的
  `SourceRepoEntry.trust_state` 转移方法）尚未抽取，仍在原处；
  规则解释器、执行管线、快照/目录读取模型在后续批次。
- mini-client 验收标准尚未达成：本批只有 manifest 核心，
  不宣称 SDK 可用。
