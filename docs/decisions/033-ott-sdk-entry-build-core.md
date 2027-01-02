# ADR-033: OTT SDK 抽取第十二批——entry 拼装纯核心（Phase 3b-part12）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-032 收尾时判断“解释器外共享纯段已抽完；下一批再评估是否宣告
3b 完成并转入 Phase 4，或继续绞杀 ott_script_safety 的 AST 纯判定段”。
复查解释器残段发现还有最后一块纯拼装未抽：`OttRuleInterpreter._build_entry`
（约 40 行）除时间戳一行外全部是纯计算——标题回退、确定性身份、
authority 解析、来源元数据、preview 截断与 `normalize_summary` 固定形状
拼装，调用的构件（`entry_title` / `entry_identity` /
`resolve_entry_authority` / `entry_source_label` / `entry_tags` /
`normalize_summary`）此前各批已全部落在 `ott_sdk` 内，只剩拼装本身
还留在解释器里。把它抽完，解释器就只剩 DNS 解析、网络抓取、DSL 求值、
正则子进程与 bs4 执行——3b 的解释器绞杀收尾。

## 决策

- 新增 `ott_sdk.pipeline.build_entry(extracted, rule, rule_id, page, url,
  authority, fetched_at)`，原样迁移 `_build_entry` 的拼装逻辑，语义零改动。
- 时间戳不进纯函数：原 `datetime.now(timezone.utc).isoformat()` 一行
  仍在解释器 `_build_entry` 薄壳里生成并作为 `fetched_at` 参数注入——
  纯函数不自己取时间，否则不再是纯函数。
- 解释器 `_build_entry` 收敛为单行委托；随之删除解释器内不再使用的
  5 个 pipeline 构件导入与 `ott_normalization.normalize_summary` 导入，
  其余调用方（`list_entries` 抓取循环）与全部旧测试零改动。
- 新增测试 `tests/test_ott_sdk_entry_build.py`（12 条纯函数测试，
  不引 integration、不做网络）：固定形状与调试字段、authority 空/非空、
  label 与 tags 回退、标题回退与 preview 截断、entry_id 不掺 page 而
  revision 掺 page、同输入确定性、fetched_at 直传。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `preview` 为 `content[:200]`，`char_count` / `charCount` 双写同值；
  `content` 缺省 `""`，`title` 缺省时回退 `content[:60]`。
- `entry_id` = sha256(content) 前 16 hex，不掺 page（联邦去重依赖）；
  `current_revision_id` = sha256(`f"{url}:{page}"`) 前 12 hex，掺 page。
- `authority` 为空回退 `rule:{rule_id}`（同时作 `source_key`）；
  `source_label` = `rule.label` 或 `rule_id`；`tags` 非 list 回 []。
- 固定形状经 `normalize_summary` 归一后再补回 `content`
  （normalize 不保留该字段）与 `_rule_id` / `_page` 调试字段，顺序与原实现一致。

## 不做

- DNS 解析、网络抓取、DSL 求值、正则子进程、bs4 执行、抓取循环未动：
  属执行层或非纯函数，仍在解释器。
- `ott_script_safety` 的 AST 纯判定段未动：那是 3b 完成宣告前的
  最后一块候选，留待下一批评估（整模块迁移或宣告 3b 完成转入 Phase 4）。
- 3b 至此：解释器纯段已抽完；下一批只剩“宣告 3b 完成”与
  “绞杀 ott_script_safety”二选一，不再有解释器残段可抽。

## 验证

- ruff format 通过；新增文件与 pipeline ruff check 通过；
  解释器文件 ruff check 的 3 项（I001 / BLE001 / UP017）与干净树逐项相同，
  均系既有问题，非本批引入。
- 定向测试 120 通过 + 2 基线既有失败
  （test_ott_rule_interpreter TestJsonDepthGuard，干净树同复现）；
  全量 1378 通过、4 跳过、28 失败 + 6 错误，失败集与
  hidden_files/fail_after.txt 基线逐项一致，无新增失败。
