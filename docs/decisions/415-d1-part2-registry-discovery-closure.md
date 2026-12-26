# ADR-415: D1-part2 注册表发布签名流程与客户端发现页只读展示（D1 收口）

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：ott-source-hub 发布签名流程 + typetype `ott_sdk.registry` / `RegistryAdapter` / Bridge / `HubRegistryDiscoveryDialog`

## 背景

D1-part1（typetype ARCHITECTURE 阶段表，hub 仓 ADR-001）落了注册表索引骨架：
`registry.json` + schema + 治理/下架 + 零依赖校验，但留了两个待办：注册表发布
签名流程，与客户端发现页只读展示。D1 的验收是“索引 schema 校验通过；客户端能
列出索引里的 hub，不自动订阅”。本轮收口 D1，不再开新的个人中心 Phase（系列止于
Phase 133）。

## 决定

### 1. 发布签名流程（hub 仓，见该仓 ADR-002）

- `tools/registry_sign.py --key-file <32 字节种子文件> [--require]`：维护者签发，
  复用 `tools/hub.py` 的纯 Python Ed25519 与 canonical 口径（去掉 trust 后的
  canonical JSON），与 manifest 签名同一约定。形状先验、推导公钥与已登记
  `trust.pubkey` 不一致拒签、每次改内容后必须重签。
- `tools/registry_check.py --verify`：形状通过后再验 `trust.signature` 对
  `trust.pubkey`；不通过整份索引拒绝。不加 `--verify` 时保持形状-only（PR 门禁
  不需要私钥）。
- **已发的示例索引仍未签名**（`required: false`，无 signature）：注册表私钥种子
  不在本环境，签名只能由维护者在发布时执行；本轮不伪造签名、不生成替代密钥对
  去签示例索引——那会把一个测试密钥写进信任根。

### 2. 客户端只读发现（typetype）

- `ott_sdk.registry`（新纯核心）：`parse_registry_index`（校验口径与 hub 仓
  `registry_check.py` 一一对应）、`signature_status`（`signed-valid` /
  `signed-invalid` / `unsigned`，复用 `ott_sdk.manifest.verify_manifest_signature`）、
  `list_hubs`（active 在前、unmaintained 在后、suspended 默认不列出）、
  `fetch_registry_index`（任何抓取/解析失败返回 None；`trust.required=true`
  且签名无效/缺失时整份拒绝）。**只读**：不订阅、不写盘、不改任何信任状态。
- `RegistryAdapter.refreshRegistryIndex(force)` + `getRegistryIndex()`：后台 Worker
  拉取；抓取走容器注入的 `OttCachedFetcher`（缓存层：命中直接返回、过期先给旧值、
  force 才绕过缓存读；缓存目录 `registry_cache_dir()/registry-index`，路由复用
  OTT/OTA 共用的 SmartRouteSelector），未注入时回退标准库直抓（测试/CLI 环境）。
  信号 `registryIndexLoaded(object)` / `registryIndexFailed(str)` /
  `registryIndexLoadingChanged`，Bridge 同名转发 + Slot（见
  `docs/reference/bridge-slots.md`）。
- `HubRegistryDiscoveryDialog.qml`：发现页对话框本体，打开即拉取索引，列出 hub
  （名称/状态/描述/标签/背书数/manifest 地址）与签名状态；订阅按钮只把
  `manifest_url` 交给既有 `bridge.addRepo`（仍走拉 manifest → 验该 hub 自己的签名
  → TOFU → 用户显式确认），与目录 manifest 直加按钮同语义（不发订阅成功信号）。
  入口为 `HubAddRepoDialog` 的「浏览注册表」按钮（`discoveryRequested` 信号），
  页面只做实例化与接线。组件内不调用任何写操作（removeRepo / setRepoEnabled /
  confirmRepoTrust）。

### 3. 已知局限

- 发现页订阅成功后不发“订阅添加成功”提示（与目录直加一致，列表本身经
  `reposChanged` 刷新）；如需补提示，属 D2 订阅管理 UI 的范围。
- 发现页列表用 Repeater 直铺（注册表当前 1 个 hub）；注册表变大后如需虚拟化
  列表，属 D2 的范围。
- 密钥轮换流程不在 D1 范围（见 hub 仓 ADR-002）。

## 校验

- typetype：`tests/test_ott_sdk_registry.py` 8 项（形状、签名三态、排序/过滤、
  抓取失败折叠、required 拒收、已发 registry.json 实地解析）；
  `tests/test_qml_hub_registry_discovery_dialog.py` 4 项（组件 + qmldir、只读契约、
  入口按钮、页面接线）；`tests/test_registry_adapter.py` /
  `tests/test_ott_bridge_federation.py` 回归通过；ruff check/format 全过；
  全量测试与 `fail_after.txt` 基线比对（见提交信息）。
- hub 仓：`pytest tools/test_registry_sign.py` 8 项通过；
  `hub.py validate && build --check && verify && fixtures` 全过；
  `registry_check.py` 形状通过，`--verify` 对当前未签名示例索引正确拒绝。

## 后果

- 正面：D1 验收达成——索引可验签发布、客户端能只读列出 hub 且不自动订阅；
  发现与信任彻底解耦（索引被投毒的最坏后果仍只是“推荐了一个坏 hub”）。
- 负面：多了一个发布签名步骤（维护者每次改索引后重签）；发现页多一次网络
  拉取（缓存层兜底，离线读缓存）。
- 不做的事：D1 不做客户端订阅管理（D2）、不做背书验签（D3）、不做文本投稿（D4）。
