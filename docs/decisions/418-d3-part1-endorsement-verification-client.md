# ADR-418: D3-part1 背书验签客户端（已验背书数进发现页数据）

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：`ott_sdk/endorsements.py` / `ott_sdk/registry.py` / `tests/test_ott_sdk_endorsements.py` / 发现页数据透传

## 背景

D1 在 `registry.py` 里把 `hubs[].endorsements` 的数组长度直接当成展示的背书数
（`endorsements=len(endorsements)`）。当时 schema 只记了形状，任何人塞一条 128 位
hex 就能冒充“被 N 个 hub 背书”。D3 验收的第一条是“一份伪造背书被验签拒绝”——
客户端必须在展示前验签。本轮落后端的验签与计数；发现页 UI 的背书数展示形态
（无效背书提示等）是 D3-part2。

hub 仓同轮落地 ADR-003：背书文件格式、签发（`registry_endorse.py sign`）、聚合
（`aggregate`）、发布形态复核（`registry_check.py --verify-endorsements`）。

## 决定

### 1. 新纯核心 `ott_sdk/endorsements.py`：验签规则与 hub 仓同一套

- `endorsement_message_bytes(target_repo_id, target_pubkey_fingerprint)`：
  签名消息是 `(repo_id, 指纹)` 二元组的 canonical JSON，与 hub 仓
  `registry_endorse.endorsement_message` 逐字节相同；两端测试钉死同一串字节，
  一端改口径另一端即红（`test_message_bytes_match_hub_side_tool` 直接 import
  hub 仓工具文件比对）。
- `verify_endorsement_signature`：cryptography Ed25519 验签；任何格式/验签错误
  返回 False，不抛异常。
- `verify_endorsement` / `summarize_endorsements`：规则顺序与 hub 仓一致——
  先形状、再身份（背书人须为已列 hub、不许自背书）、再绑定（目标指纹须与
  登记一致，换 key 后旧背书自动失效）、最后验签；同一目标每个背书人只计
  一份，第二份记重复无效。背书人公钥取自注册表登记，不另行带外取 key。

### 2. `RegistryHub.endorsements` 的语义改成“验签通过的背书数”

- `endorsements`：验签通过数——这就是发现页展示的“被 N 个 hub 背书”里的 N。
- 新增 `endorsements_raw`（数组原始条数）与 `endorsements_invalid`（无效条数），
  供复核与 part2 的无效提示用。
- `registry_hub_to_dict` 三个字段都透传；QML 发现页现成的 `背书 %1 个`
  （`HubRegistryDiscoveryDialog.qml`）取 `modelData.endorsements`，本轮不改
  QML，展示数自动变成已验数。part2 再决定无效背书的展示形态。

### 3. 验签失败不拒绝整份索引

- 一份伪造背书只让自己不计入（`endorsements_invalid +1`），绝不拖垮整份
  注册表的展示。这是与 `trust.required` 的注册表签名有意不同的分层：
  注册表签名坏了是索引本身不可信（整份拒绝），背书坏了只是某条推荐信号
  不可信（只丢该条）。
- 形状错误仍拒绝整份索引（与 D1 口径一致）：签名不是 128 位 hex、缺
  `endorser_repo_id` 等属于发布方 bug，不是攻击，由 `parse_registry_index`
  的形状校验在前挡掉；hub 仓 `registry_check.validate_registry` 同口径。

### 4. 两遍解析

`_parse_hub` 只做形状校验并原样带回背书列表；`parse_registry_index` 建好
全索引指纹表后再逐 hub 调 `summarize_endorsements`。背书验签需要“背书人
必须是已列 hub”的全表信息，一遍解析拿不到。

## 不做的事

- **发现页 UI 改动**（无效背书提示、背书人列表）：D3-part2。
- **背书排序权重**：只计数、不加权（与 hub 仓 ADR-003 一致）。
- **注册表 `trust` 签名口径**：不动，仍是 D1-part2 的去 trust canonical JSON。

## 验证

- 新增 `tests/test_ott_sdk_endorsements.py` 6 项：消息字节钉死 + 与 hub 仓工具
  互查、真密钥验过/篡改/错 key/格式错拒绝、验签规则（未知背书人/自背书/
  缺字段/坏形状）、汇总（有效 1 + 伪造/重复/未知/过期指纹各 1 → 已验 1、
  无效 4）、`parse_registry_index` 集成（已验 1、原始 2、无效 1）。
- 既有 `tests/test_ott_sdk_registry.py` 8 项更新断言后全过：样例里的伪造背书
  （`"a"*128`）现计已验 0、原始 1、无效 1；已发 registry.json 实地解析仍通过。
- ruff check/format 改动文件通过；全量测试与基线比对见本轮小结（新增失败 0）。
