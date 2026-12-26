# ADR-465: 认领中间态客户端展示（注册表 claims → 组头「已认领」+ 详情认领文案）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`ott_sdk/registry.py`（claims 解析）/ `ott_sdk/manifest.py`（`source_id` 归一化）/ `ott_sdk/federation.py`（`_source_id` 注入）/ `integration/ott_federation_provider.py`（`source_meta.source_id`）/ `presentation/adapters/registry_adapter.py`（认领标注 + 索引加载重发）/ `models/dto/catalog_entry.py`（`claimed_by`）/ `presentation/models/open_library_model.py`（`claimedBy` role）/ `qml/helpers/SourceBadges.js` + `RepoEntriesPanel.qml` + `SourceInfoDialog.qml` + `HubRepoDialogs.qml` + `TextLoadHubPage.qml`（展示）；协议层 `source_id` 见 open-typing-texts spec，hub 侧 claims 发布见 ott-source-hub ADR-011

## 背景

ADR-462/463/464 三轮遗留的“认领中间态滞后”：认领登记只活在 hub
仓内的 `claims.json`，客户端读不到。源被认领、但 manifest 的
`rights.status` 还没从 `unmaintained` 改回 `active` 时，客户端只能
继续显示“无人维护”——明明有人接手了，用户看到的还是“没人管”。
两个根因：

1. hub 侧 `validate_claims` 曾拒绝认领与 `unmaintained` 共存，中间态
   根本记不下来（hub ADR-011 已废止该规则）；
2. manifest 里没有 hub 本地认领键：认领登记用的是 adapter 包 id
   （如 `texts-library`），而 instance 源的 authority 是
   `texts.ott-source-hub`——客户端拿不到认领键就匹配不上。

本轮是 09:00 方向提问的“L0 Issue 模板 + 文本源认领”选项的延续；
用户截至本轮未回复，未重问——沿提问选项自主推进。其余选项状态
不变：带签名注册表正式发布需维护者私钥、不在本机；52dazi 仍
backlog、需用户 4 个决定。

## 决定

### 1. 认领键：manifest 源可选 `source_id`（协议层已接受）

- 四类被服务源（instance / rule / bridge / script）可声明
  `source_id`；repository-ref 不带（它不是源）。
- 归一化保留 `source_id`（空串/非字符串丢弃、不拒整条源；键只在
  非空字符串时出现，与 `ipfs_cid` 同款条件写出口径）。
- rule 源可省略 `source_id`，客户端回退到 `rule_id`（与登记口径
  一致：hub `build_source` 给 rule 源盖的 `source_id` 即 `rule_id`）；
  其余三类无声明即空串，无回退。

### 2. 注册表 claims：严格解析，与 `ipfs_cid` 同款口径

- `RegistryIndex.claims: tuple[RegistryClaim, ...]`，
  `RegistryClaim(repo_id, source_id, claimed_by, since)`；
  `registry_index_to_dict` 恒含 `claims`（缺失兼容旧索引为空列表）。
- 形状错 / `claimed_by` 非法 handle / `since` 非法日期 /
  `repo_id` 不是已列 hub / 同一 `(repo_id, source_id)` 重复 →
  整份索引拒绝（`RegistryError`），不做部分接受。
- `since` 只校验格式，不校验“不得在未来”——客户端时钟可能偏，
  未来日期由 hub 发布侧在 `validate_claims` 把关。

### 3. 认领只改展示，不改状态、不改服务（边界，写死）

- 标注只在 `rights.status == unmaintained` 时改变展示：组头徽章
  「无人维护」→「已认领」，详情弹窗权利状态行出「已由 @<handle>
  认领，源信息待更新」（无 handle 时「已有人认领，源信息待更新」）。
- `disputed` / `taken-down` 不受认领影响；条目继续服务；
  客户端不做认领过期强制（注册表是权威——只要认领还在注册表里，
  就显示“已认领”）；认领不自动把状态翻回 `active`（那是维护者的
  显式动作）。

### 4. 标注是机会性的：索引加载时重发已缓存条目

- 认领标注发生在适配器层（`RegistryAdapter._annotate_claims`），
  按 `(repo_id, source_id)` 查最近一次加载的注册表索引缓存；
  形状非法的 claim 跳过，不污染整批。
- 标注返回浅拷贝，不改动联邦/目录缓存的原始 dict。
- 索引加载后（`_on_registry_index_loaded`）重发一次已缓存条目
  （ADR-464 的 CID 同步同款位置），否则“已认领”要等下次刷新才
  出现；不新增后台拉取——发现页打开时即触发索引加载。

### 5. 展示链：`_claimed_by` → `claimedBy` role → 徽章/文案

- 联邦 `apply_repo_meta` 注入 `_source_id`；provider 的
  `source_meta` 带 `source_id`；`CatalogEntry.claimed_by` 取
  `_claimed_by`（缺省 `""`）；模型 `_Group.claimed_by` + 新
  `claimedBy` role（取组内首条条目）。
- QML：`SourceBadges.claimedBadgeLabel()` → 「已认领」；
  `claimedStatusText(claimedBy)` 带 handle 插值；组头徽章与详情
  弹窗 `_rightsStatusText` 只读属性在 `unmaintained && claimedBy`
  非空时选用认领文案，其余口径不动（同一组头只亮一个徽章）。

## 验证

- 新 `tests/test_ott_registry_claims.py`（解析/往返/`find_claim`/
  缺失兼容/坏 handle/坏 since/未知 repo/重复/缺字段与多余字段/
  非对象 + 已发注册表实地解析 6 条认领与 `claims.json` 逐条一致）；
  新 `tests/test_ott_claims_source_id.py`（四类源归一化保留、空串/
  非字符串丢弃、`apply_repo_meta` 注入、provider `source_id` 与
  rule 回退、`CatalogEntry.claimed_by`）；新
  `tests/test_registry_adapter_claims.py`（无缓存原样、有缓存标注、
  不动原 dict、形状非法跳过、索引加载重发、条目加载路径标注）；
  模型 `claimedBy` role 测试（`test_open_library_model.py`）；
  既有 `test_ott_sdk_federation_repo_meta.py` 期望 dict 补
  `_source_id: ""`。
- 新场景 `tools/ui_probe/scenarios/app_open_library_claimed.yaml`
  26/26 通过：索引未加载前仍是「无人维护」；走发现页加载播种索引
  （fetcher 缓存命中）后组头翻为「已认领」、「无人维护」不再出现、
  组内 3 条条目仍在、详情弹窗出「已由 @whynusn 认领，源信息待更新」。
  场景中途修了两处真问题：`claimedStatusText` 漏了 `@`
  （`SourceBadges.js`）；`count: 0` 断言在 0 命中时先报“未找到节点”
  （改用 `exists: false`）。
- 截图 `hidden_files/screenshots/adr465/`：before（worktree
  `0bc5f83`，无 claims 索引）vs after 对照——组头「无人维护」→
  「已认领」、详情权利状态行「无人维护，内容继续提供，但可能过时」
  →「已由 @whynusn 认领，源信息待更新」，同位置同样式；离屏透明
  仍为已知渲染 artifact，非产品 bug。
- `ruff check` + `ruff format --check` 通过；全量测试与
  `fail_after.txt` 基线比对（见提交信息）。

## 遗留

- 注册表 claims 目前只再发布 hub 仓 `claims.json` 的 6 条认领；
  新认领仍走 hub 仓 PR（`docs/claiming-a-source.md`），客户端不
  接受认领写入。
- 带签名注册表正式发布仍需维护者私钥，不在本机；`since` 的“不得
  在未来”只在 hub 发布侧校验，客户端不重复校验。
