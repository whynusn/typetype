# ADR-419: D3-part2 发现页背书展示收口（背书人明细 + 无效背书提示）

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：`ott_sdk/registry.py` / `HubRegistryDiscoveryDialog.qml` / 发现页对话框契约测试

## 背景

D3-part1 落了背书验签后端：`RegistryHub.endorsements` 是验签通过数，
伪造背书只记 `endorsements_invalid`，QML 现成的“背书 N 个”自动取已验数。
但发现页当时只展示了一个数字——用户看不到“谁背书了”，也看不到“有背书
被验签拒绝了”。D3 验收的第二条是“背书数正确展示”，收口形态是本轮决定。

## 决定

### 1. `RegistryHub.endorsed_by`：只透传验签通过的背书人 repo_id

- `summarize_endorsements` 在 D3-part1 已返回排序后的 `verified_endorsers`；
  本轮只是把它穿过 `RegistryHub.endorsed_by` → `registry_hub_to_dict`
  的 `"endorsed_by"` 字段，不新增任何验签逻辑、不改验签口径。
- 无效背书只有计数、没有名单：`endorsements_invalid` 进 QML 做提示，
  伪造者的 repo_id 不进展示字段——不给伪造者曝光位，也不在界面上
  替它背书“存在过”。

### 2. 发现页每行补两行 Caption，不动订阅流程

- 背书人行（`endorsed_by` 非空时显示）：“由 X、Y 背书”，列 repo_id。
  只显示 repo_id、不显示维护者姓名：背书条目本身只含 `endorser_repo_id`，
  姓名要另查注册表人名表；本轮不引入这个查找，保持一处事实源。
- 无效提示行（`endorsements_invalid > 0` 时显示）：“N 条背书未通过验证，
  已忽略”，用 `systemCriticalColor`。含义是“这条推荐信号有掺假，已剔除”，
  不是“这个 hub 不可信”——hub 本身的信任仍走订阅时的 manifest 验签 + TOFU。
- 两行都只读；对话框仍不调用任何写操作（契约测试锁死）。

### 3. D3 收口：验收两条全部覆盖

- “一份伪造背书被验签拒绝”：D3-part1 后端测试覆盖（`test_ott_sdk_endorsements.py`
  + `test_ott_sdk_registry.py` 的伪造背书断言）；本轮新增
  `test_index_to_dict_exposes_verified_endorsers_and_invalid_hint`：一条真签
  + 一条伪造签进同一 hub，真签进 `endorsed_by`、伪造签只进无效计数。
- “背书数正确展示”：后端已验数进 QML 的“背书 N 个”；本轮补背书人明细与
  无效提示，契约测试断言 QML 引用了 `modelData.endorsed_by` /
  `modelData.endorsements_invalid`。

## 不做的事

- **背书排序权重**：只计数、不加权（与 hub 仓 ADR-003 一致）。
- **背书人姓名解析**：只展示 repo_id，不另查人名表。
- **hub 仓改动**：展示层只消费已发布的 registry.json 字段，本轮 hub 仓无改动；
  注册表内仍是 1 个 hub、0 条背书，首份真实背书待社区 hub 列入后产生。
