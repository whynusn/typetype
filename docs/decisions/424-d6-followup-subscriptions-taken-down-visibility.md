# ADR-424: D6 后续——「我的订阅」展示已下架源（taken-down 可见性）

<!-- 状态: accepted | 决策日期: 2026-11-13 | 最后验证: 2026-11-13 -->

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`ott_sdk` 摘要 + `SubscriptionsDialog`）
> 前置：ADR-423（D6-part2，源级 rights 落地）未决项

## 背景

D6-part2 落地了 taken-down 强制门禁：已下架源不建客户端、不服务条目、
已落盘快照隐藏但本地保留。但订阅摘要（`repo_summary`）的 `authorities`
仍按 manifest 全量计数——订阅行显示「N 个源」，其中被下架的源在开源
文库里没有条目组。用户在「我的订阅」里看到的订阅行仍在、条目组却凭空
消失，没有任何解释：是网络问题、源空了，还是被下架了，无法区分。
ADR-423 把这一点记为未决（「如用户需要『已下架订阅』提示，另立项再做」），
本 ADR 即该立项：只做可见性，不动门禁、不动订阅/载入流程。

## 决定

1. **摘要透传已下架源（`ott_sdk/federation.py`）**：新增纯函数
   `taken_down_sources(manifest)`，按 sources 顺序返回
   `{"label", "authority"}` 列表；只收 `rights` 为 dict 且
   `rights.status == "taken-down"` 的源（缺 rights / 非 dict /
   非法 status 一律按 active 计，与 `_build_clients` 的防御口径一致）；
   label 回退链为 manifest `label` → authority → type；无 authority
   的源（repository-ref / 未知类型）仍列出，authority 为 `""`。
   `repo_summary` 四分支恒含 `taken_down_sources` 键（禁用 / 不兼容 /
   拉取失败分支为空 list，正常分支按上式计），与 `authorities` 的
   manifest 全量计数口径互不干扰。
2. **单源 authority 推导收敛**：新增 `_manifest_source_authority(source,
   repo_id)`，与 `manifest_source_authorities` 同口径（instance 非空
   才收、rule 经 `rule_authority`、script / bridge 指纹、空值回退
   `"script"` / `"bridge"`、未知类型返回 `""`），供两处共用；口径改动
   只改这里。`manifest_source_authorities` 行为不变（既有测试全过）。
3. **订阅行两处可见提示（`SubscriptionsDialog.qml`）**：
   - 行内「已下架」红徽章（`subscriptionTakenDownBadge`，1 个只显示
     「已下架」，多个显示个数），文案/配色走 `SourceBadges.js` 的
     `rightsStatusLabel/Color("taken-down")`（D6 已有单一事实源）；
   - 状态行文案：部分下架报「N 个源 · M 个已下架」，全部下架报
     「全部 N 个源已下架」；状态级别随之升级（部分 → caution，
     全部 → critical）。摘要缺 `taken_down_sources` 时按 0 计
     （旧缓存兼容）。
4. **不做的事**：不改 taken-down 门禁（仍不建客户端、不服务）；不改
   `authorities` 的全量计数口径（订阅行「N 个源」仍是 manifest 声明数，
   下架数另行报出，不偷换定义）；不在 `RepoConfigDialog` / 源详情里
   再展开下架清单（订阅行提示已够定位，详情展开另立项再做）；
   不碰 hub / 协议仓（摘要字段纯客户端侧消费）。

## 未决 / 后续

- D1–D6 主线已全部收口；本项为 D6 收口遗留的唯一已知缺口，至此补齐。
  下一轮按用户新方向排期；如无新方向，优先处理 backlog（52dazi
  官方格式 4 个待决策点仍需用户拍板，不擅自开工）。
- manifest 签名仍为无签名状态（D4 起的既有状态）；hub CI 的 schema
  job 仍钉扎协议仓 tag `v1.2.0-rc1`（ADR-008 已记，维护者发布时处理）。
- `docs/decisions/README.md` 索引停在 ADR-013，420–424 均未登记，
  与近期惯例一致，本轮不单独补。
