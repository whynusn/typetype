# ADR-707: 脚本/桥接/规则条目生产者形状收口——容器不再 str() 垃圾化成正文与身份

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/normalize.py`（clean_identity / clean_text
> 清洗单点公开化）+ `ott_sdk/script_entries.py` +
> `ott_sdk/federation.py`（normalize_bridge_response）+
> `ott_sdk/pipeline.py`（build_entry / entry_title /
> entry_source_label）。承接 ADR-705/706：摘要/详情/分段已收口，
> 三路条目生产者（L3 脚本、generic-http 桥接、L1 规则）拼装期
> 仍先 str() 再归一。开轮查 CI：typetype PR #55 远端仍
> 75e2d28，Linux/macOS 红为已知（修复在未推积压），Copilot
> 评审无新增；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（脚本返回值 / 桥接响应 / 提取结果毒化形态）：

- 脚本 content 为 list/dict/int/None/bool 时经 `str()` 垃圾化成
  `"['a', 'b']"`/`"12345"`/`"None"`/`"True"` 正文照常入列；
  空/空白正文也产出条目占配额（桥接早已丢弃，口径不一致）。
- 脚本 title/category 容器先 str() 成垃圾串，normalize_summary
  只认 str 反而放行；entry_id 容器/十万字被 normalize 清成
  空串，多条毒化条目同空 id 在 finalize 去重时互相吞掉；
  revision_id/source_key 容器清成空串而非协议缺省。
- 桥接 entry_id/title/preview/source_key/category 全部
  str(容器) 垃圾化（`"{'i': 1}"` 当 entry_id），entry_id 与
  source_key 十万字无界直达下游，数字字段被强转成字符串身份。
- 规则 build_entry 的 extracted content 为容器时
  entry_identity 对其调 encode 抛 AttributeError，整源崩；
  title/label 容器原样进 entry。

## 决策

1. **清洗单点公开化** `clean_identity` / `clean_text`
   （ott_sdk.normalize，复用 ADR-705 的 _identity/_text）：
   身份只认非空 str 且 ≤4096，非法回调用方 fallback；
   展示文本只认 str 并截断，非法回 fallback。生产者拼装期
   共用，不再各自 str()。
2. **脚本条目**：content 只认 str 且非空白，否则丢弃（与
   桥接同口径）；entry_id 非法回内容 hash 派生、revision/
   source_key/source_label 非法回协议缺省、title/category/
   fetched_at 容器回空。合法条目逐字不变。
3. **桥接条目**：entry_id 非法回 `bridge:` + 内容 hash、
   source_key 非法回 `bridge`、title/preview/category 非法
   回缺省文案/正文前 80 字/空；数字不再强转身份。
4. **规则条目**：build_entry 的 content 非 str 归空串、
   entry_title 的 title/content 只认 str、entry_source_label
   的 label 只认 str 回 rule_id。提取器正常产出（恒 str）
   行为不变。

## 验证

- 收口测试 11 则
  （`tests/test_adr707_producer_entry_shape_closure.py`）：
  清洗单点、三路毒化回退、合法条目不变、超界身份不透传。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 脚本空/空白正文条目自本 ADR 起丢弃；真有「空条目占位」
  需求的脚本应返回非空正文（与桥接口径一致，有意为之）。
- decorate_source_entries / finalize_entries 对已产出条目
  仍只做装饰与去重，不二次清洗——生产者已收口，防御纵深
  留待出现第四路生产者时再评估。
