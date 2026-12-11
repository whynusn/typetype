# ADR-706: 条目详情与分段远端形状收口——error 信封不再冒充详情

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/normalize.py`（normalize_detail /
> normalize_segment 单点）+ `integration/ott_client.py` /
> `ott_sdk/hub_client.py`（两客户端共用）+
> `ott_sdk/federation.py`（屏蔽判定）+
> `ott_sdk/endorsements.py`（problems 有界）。
> 承接 ADR-705 已知局限两项。开轮查 CI：typetype PR #55
> 远端仍 75e2d28，Linux/macOS 红为已知（修复在未推积压），
> Copilot 评审无新增；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（远端 JSON 毒化形态）：

- 详情/分段是摘要归一化之后最后一块原样透传：service 返回
  error 信封 `{"error": {...}}` 被当详情返回，不再试
  static/镜像，上层只报「条目无内容」；entry_id/title/
  content/content_hash 容器、char_count 巨数、未知字段
  十万字全部原样进下游。
- `content_hash: ["x"]` 对屏蔽 set 做 `in` 判定抛
  TypeError（unhashable），`is_blocked_detail` 与
  `finalize_entries` 双崩点。
- 静态分段 fetch_text 返回非 str（注入/缓存毒化）时
  build_static_segment 对 list 调 encode 抛 AttributeError；
  service 分段 index 巨数、start 负数、end 上标数字、
  content 非 str 原样透传。
- 背书 problems 内嵌 endorser repr 无界：十万字
  endorser_repo_id 让一条 problem 长 100054 字。

## 决策

1. **归一单点** `normalize_detail` / `normalize_segment`
   （ott_sdk.normalize，两客户端共用，薄转发同步导出）：
   只留协议已知字段逐字段清洗（身份 ≤4096 超界回空、
   展示文本只认 str、计数钳 [0, 10^15]、content_mode
   只认 inline/segmented、tags 封顶），未知字段丢弃；
   合法详情/分段逐字不变（char_count 双写同值与摘要
   同口径），输入不被改动。
2. **非法候选回 None 继续试下一候选**：非 dict、error
   信封（有 error 且无 str 正文）、content 在场却非 str
   或超 16M 字；segmented 详情合法省略 content 不判
   失败。分段 content 必须为有界 str，身份/index 缺失
   或非法回请求方值，end_char 不大于 start_char 且有
   正文时按 start+len(content) 修正。
3. **静态分段非 str 正文**两客户端均回 None，不进
   build_static_segment。
4. **屏蔽判定只认 str** content_hash，容器不命中不崩
   （rule/script/bridge 条目不经详情归一，防御纵深）。
5. **背书 problems 有界**：endorser 标签截 128 字加
   省略号，endorser_repo_id 超 4096 按无效计（仍只
   拖累自己、不拒整份索引，哲学不变）。

## 验证

- 收口测试 29 则
  （`tests/test_adr706_detail_segment_shape_closure.py`）：
  合法不变、error 信封回退 static、容器字段清洗、
  未知字段丢弃、分段毒化修正、两客户端接线、屏蔽
  unhashable、problems 有界。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 未知字段丢弃意味着协议新增字段需先登记进归一白名单
  才透传（与 summary 固定形状同口径，有意为之）。
- 正文 16M 字封顶为防毒化口径；真有超限合法 inline
  全文应走 segmented，届时上调常量即可。
