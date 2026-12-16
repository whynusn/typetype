# ADR-423: D6-part2 客户端侧：源级 rights 落地（taken-down 停用 / disputed 警告）与收口

<!-- 状态: accepted | 决策日期: 2026-11-13 | 最后验证: 2026-11-13 -->

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`ott_sdk` 归一化/装饰/可见性 + 联邦门禁 + 快照目录 + 开源文库视图）

## 背景

D6-part1 在协议仓与 hub 仓落地了源级 `rights`（license / provenance / status，
协议仓 `$defs.sourceRights`，hub ADR-008），typetype 侧只同步了 fixture
（ADR-422），`_normalize_source` 仍丢弃 `rights`——客户端既不停用已下架源，
也不展示争议警告。D6 收口要求客户端把 `rights.status` 落成强制门禁，
把 `rights` 落成用户可见信息，并用演练证明两条红线（违规投稿被 CI 拦截、
下架源停用）真实生效。

## 决定

1. **归一化保留 rights（`ott_sdk/manifest.py`）**：新增
   `_normalize_source_rights`，五种源类型全部保留归一化后的 `rights`；
   ott-script 的 `rights` 合并 `min_api_level` 与治理三字段。客户端侧
   宽容口径（与 hub build 的严格报错不同）：非法 license/status 回退
   缺省（`unknown` / `active`），不丢整条源；provenance 超 200 字截断
   （schema maxLength）；缺 `rights` 即 `unknown` + `active`
   （D6-part1 语义）。
2. **taken-down 是强制门禁，不是展示**：`OttFederationProvider._build_clients`
   跳过 `rights.status == "taken-down"` 的源——不建客户端、不进
   `list_authorities`，`materialize` / `get_entry` / `get_segment`
   随客户端缺失返回 None。`taken_down_authorities()` 供目录层查询；
   同 authority 跨仓冲突时活跃源优先（已有活跃客户端的不计入）。
3. **已落盘快照隐藏但不删除**：`is_snapshot_visible` 新增
   `taken_down_authorities` 参数；`SnapshotCatalogService` 视图隐藏
   taken-down 源的快照，`_purge_dropped_sources` 将其排除在掉线源清理
   集之外（本地保留备审计，恢复 active 后无需重新物化即重新可见）。
   `rights` 是展示 + 门禁元数据，永远不参与 manifest 签名验签与
   TOFU 信任判定（协议仓 schema 同款隔离）。
4. **disputed 继续服务、明确警告**：`apply_repo_meta` 把 `rights` 注入
   条目 `_rights_license` / `_rights_provenance` / `_rights_status`；
   `CatalogEntry` 与 `OpenLibraryListModel` 增加 `rightsStatus` 角色，
   组头在 disputed 时亮「权利争议」徽章（`SourceBadges.js` 单一事实源）；
   `SourceInfoDialog` 增加权利信息区（内容许可 / 内容来源 / 权利状态），
   `openSourceInfo` 由五字段扩展为八字段，数据来自条目 `_rights_*`。
5. **收口演练（本轮实测）**：hub 侧 `python tools/hub.py texts`——
   含合规词 `赌博` 的投稿被拦截（exit 1）、缺 `license` 文件头的投稿
   被拦截（exit 1），删除后检查恢复通过；typetype 侧合成 manifest 演练——
   hitokoto 源标 `taken-down` 后不在服务集、`taken_down_authorities`
   命中、`materialize`/`get_entry` 为 None，jisubei 源标 `disputed`
   后正常服务且条目带 `_rights_status == "disputed"`。

## 未决 / 后续

- D6 全部完成：D1–D6 主线收口。后续工作按用户新方向排期。
- manifest 签名仍为无签名状态（D4 起的既有状态）；hub CI 的 schema job
  仍钉扎协议仓 tag `v1.2.0-rc1`，tag 升级由维护者发布时处理（ADR-008
  已记，此处不重复展开）。
- taken-down 源在「我的订阅」列表中暂无单独展示：该源的订阅行仍在，
  条目组消失；如用户需要「已下架订阅」提示，另立项再做。
