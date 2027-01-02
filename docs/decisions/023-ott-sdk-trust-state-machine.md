# ADR-023: OTT SDK 抽取第二批——TOFU 信任状态机纯核心（Phase 3b-part2）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-022 抽出 manifest 纯核心时明确留口：TOFU 状态机尚未抽取，
一部分在 `config/runtime_config.py` 的 `SourceRepoEntry` 转移方法
里。原实现分两处，且分支语义只能靠集成测试（真实签名 +
RuntimeConfig 文件）覆盖：`RepoManifestCache._verify_trust` 的
验签判定分支，与 `RuntimeConfig.confirm/reject_source_repo_trust`
的用户确认/拒绝分支。

## 决策

- 新增 `src/backend/ott_sdk/trust.py`，边界比 manifest 包再收紧
  一格：仅标准库，无 Qt、无应用配置、无网络、无日志、无
  cryptography——验签本身不在此，调用方先验签，再把
  `signature_valid` 结论交给本机决策。
- 纯决策函数（返回冻结 `TrustDecision`，不含持久化与日志）：
  - `decide_manifest_trust`：无签名 → unverified（不碰固定公钥）；
    签名无效/校验异常 → failed；自身撤销（须验签通过）→
    `pending_revoked`；首次固定 → `pending_new_key`；公钥变更 →
    `pending_changed_key`；pending 粘性 → `pending` 且
    `changed=False`（原实现不写盘，调用方不得为此多一次持久化）；
    其余同钥匙 → verified。分支顺序即原 `_verify_trust` 顺序。
  - `decide_user_confirm`：仅 pending + 已固定公钥 → verified。
  - `decide_user_reject`：仅 pending → unverified 并清空固定公钥
    （订阅不删除，下次刷新重新评估再次进入 pending）。
  - `TRUST_STATES` / `normalize_trust_state` 为状态合法集单一
    事实源，`SourceRepoEntry.__post_init__` 改用该集合校验。
- 调用方收敛为薄壳，语义零改动（以原集成测试为凭）：
  `RepoManifestCache._verify_trust` 只剩验签、撤销检查、持久化
  与日志；`RuntimeConfig.confirm/reject_source_repo_trust` 只剩
  持久化与日志；固定公钥变化时才传 `pinned_pubkey`（无签名/
  失败/已验证时原实现不传 pin，固定值原样保留）。
- 新增 `tests/test_ott_sdk_trust.py`（14 条纯函数测试，覆盖全部
  verdict 与不变式）；`tests/test_ott_repo_manifest.py` 的 TOFU
  集成测试与 `tests/test_runtime_config.py` 的确认/拒绝测试
  零改动通过。

## 不做

- `RuntimeConfig.update_source_repo_refresh` 的直接状态写入未动：
  它是缓存层传入的显式 etag/快照更新，不是 TOFU 决策，不属于
  本机；后续批次若收敛缓存层写入时再评估。
- 规则解释器、统一执行管线、快照/目录读取模型在后续批次。
- mini-client 验收标准尚未达成：本批只有 manifest 核心 +
  TOFU 决策，不宣称 SDK 可用。
