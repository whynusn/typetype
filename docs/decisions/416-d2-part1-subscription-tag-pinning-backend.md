# ADR-416: D2-part1 订阅 tag 钉扎后端（D2 进行中）

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：typetype `ott_sdk.pinning` / `SourceRepoEntry.pinned_ref` / `RepoManifestCache` / 联邦摘要 / `RegistryAdapter`

## 背景

D1 收口后，联邦骨架已有注册表发现与单仓订阅，但订阅只能跟随 manifest
URL 自带的 ref（通常是默认分支）：hub 一发新 tag，客户端下次刷新即静默
用上新内容，无法“钉在已验证的旧 tag 上等一等”，也无法回滚。设计文档
§二 R4 要求订阅钉扎到 tag / commit，用户点“更新到新 tag”才生效。
本轮落 D2 的后端（纯核心 + 配置 + 拉取缓存 + 摘要透传 + Adapter 槽位），
订阅管理 UI 的钉扎控件与“更新到新 tag”入口留给 D2-part2。

## 决定

### 1. 钉扎值与可钉扎地址（`ott_sdk.pinning`，新纯核心）

- `is_valid_repo_ref(ref)`：单段 git ref（tag / 分支 / commit SHA），
  1–128 字符；禁 `..` / `~` / `^` / `:` / `?` / `*` / `[` / `\` /
  `@{` / 空白与控制字符；首字符禁 `-` / `.`；尾部禁 `.` / `.lock`；
  含 `/` 的分支名（如 `feature/x`）不在此列——raw URL 上无法无歧义
  定位含斜杠的 ref 段边界，这类分支请直接把完整 ref URL 作为订阅地址。
- `pinned_manifest_url(url, ref)`：只改写
  `raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>` 的 ref 段，
  其余（scheme / host / owner / repo / path / query / fragment）原样保留。
  Pages URL、其它 http(s) URL、`file://` 返回 None（不改写、不报错）。
- `effective_manifest_url(url, pinned_ref)`：可钉扎且 ref 合法 → 钉扎后
  URL，否则原 URL。无钉扎 / 非法 ref / 不可钉扎地址时均不改写。
- 订阅协议本身（`subscribe` + TOFU + Ed25519）不动：钉扎只换拉取地址，
  验签与信任判定仍在拉到的 manifest 上按原口径走。

### 2. 配置（`SourceRepoEntry.pinned_ref`）

- 新字段 `pinned_ref: str = ""`，空串 = 不钉扎，跟随订阅 URL 自带的 ref。
  `_parse_source_repos` / `_to_dict` 往返；空值不写 JSON（与 etag /
  last_snapshot_hash 同一风格）；非法值加载时丢弃为空串。
- `RuntimeConfig.set_source_repo_pinned_ref(url, ref) -> bool`：空串清除钉扎；
  非法 ref、URL 形态不支持钉扎、订阅不存在 → 返回 False 且不写盘；
  钉扎变更即换拉取地址，旧 etag 属于旧地址的响应，一并清除（防对新地址
  误发条件请求）。

### 3. 拉取与缓存（`RepoManifestCache`）

- 拉取地址与缓存键均按钉扎后的 effective URL 派生：同一订阅的不同钉扎
  各占一个缓存槽，互不污染；解钉后原槽缓存仍在。
- 钉扎槽的 etag 与快照参照属于钉扎地址，不写入订阅全局字段：
  `_accept_manifest` 钉扎时不调 `update_source_repo_refresh`；
  `_snapshot_reference_hash` 钉扎时只看本槽缓存的 hash，忽略全局
  `last_snapshot_hash`——否则“钉回旧 tag”会被全局链误判为回滚。
  （钉扎槽的链仍有效：同一槽内 snapshot_hash 链不上的新 manifest 照样拒绝。）
- 镜像 fallback 随钉扎走：主地址失败时 jsDelivr 降级由钉扎后 URL 派生
  （`cdn.jsdelivr.net/gh/<owner>/<repo>@<ref>/<path>`），智能路由候选亦然。
- `clear_cache(url, pinned_ref="")`：传钉扎值时连同钉扎槽一并清除；
  `RegistryAdapter.removeRepo` 删除前取当前钉扎值传入。

### 4. 摘要与 Adapter

- `ott_sdk.federation.repo_summary(..., pinned_ref="")`：三分支（禁用 /
  不兼容 / 正常）均透传 `pinned_ref`；`OttFederationProvider.list_repos`
  传入订阅的 `pinned_ref`。UI 在 D2-part2 据此展示钉扎状态。
- `RegistryAdapter.setRepoPinnedRef(url, ref)`：成功 → 刷新列表 + 后台物化
  该订阅；失败 → `reposLoadFailed`（订阅不存在 / 钉扎值非法 / 地址不
  支持钉扎），不刷新不物化。

## 不做的事（留给 D2-part2）

- 订阅管理 UI：`SubscriptionsDialog` / `RepoConfigDialog` 的钉扎展示、
  钉扎输入与“更新到新 tag”入口；QML 侧的钉扎状态文案与测试。
- 每仓独立信任状态与镜像 fallback 本身已有实现（per-entry `trust_state` +
  TOFU、`_fetch_manifest_with_mirrors` / SmartRouteSelector），本轮只验证
  其与钉扎的组合（钉扎拉取同样走镜像降级），不另立新机制。

## 验证

- 新增测试：`tests/test_ott_sdk_pinning.py`（校验表 + 改写 + 提取 + 生效）；
  `tests/test_ott_repo_manifest.py`（钉扎拉取地址、双槽隔离、钉扎不写全局
  快照/etag、钉扎槽内防回滚、jsDelivr 降级带钉扎 ref、清缓存清钉扎槽）；
  `tests/test_runtime_config.py`（往返、校验、非法值丢弃）；
  `tests/test_ott_sdk_federation_repo_summary.py`（摘要透传）；
  `tests/test_registry_adapter.py`（槽位成功/失败、删除清钉扎槽）。
- ruff check / format：改动文件通过；`ott_federation_provider.py` 的 E402
  （454 行中部 import）与 `runtime_config.py` 978 行的格式偏差为 HEAD 已有，
  本轮未动（不在本次 diff 内）。
