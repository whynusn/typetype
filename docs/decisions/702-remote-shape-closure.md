# ADR-702: LLM 流式 / 更新版本与资产远端形状收口——提取单点与有界清洗

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/integration/llm_text_provider.py`（三格式帧提取）、
> `src/backend/integration/update_checker.py`（版本解析/资产清洗）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内）；voyager SSH 连接关闭，
> 待推积压不变，下轮先补推。

## 背景

ADR-701 已知局限留下的两个探针候选：llm 流式响应形状、
update_checker 超长版本段。探针实测单字段毒化：

- LLM 三格式：`delta`/`choices[0]` 为容器或字符串时
  `.get` 抛 AttributeError 中断整条流（旧 except 只收
  JSON/Key/Index/Type）；Responses/Anthropic 顶层非 dict
  同样抛错；`content`/`delta`/`text` 为 list/int 时原样
  yield，用例 `"".join` 必崩；单帧 100 万字增量无界
  直达内存与 QML 流式回调（用例最终只留 max_chars）。
- 更新检查：版本段 5000 位数字让 `int()` 撞 4300 位
  转换上限抛 ValueError，`check_for_update` 整体崩
  （违「全部失败静默」契约）；上标数字 `1²` isdigit
  为真但 int() 抛错；prerelease 数值标识符同款；
  prerelease 标识符数无界。资产 `url` 为容器时被
  `str()` 成 `"['x']"` 垃圾 URL，资产名/发布说明
  10 万字直达 QML；直链 tag/资产名含 `/ ? #` 空格
  会改写 URL 结构。

## 决策

1. **LLM 帧提取单点**：`_chat_content` /
   `_response_content` / `_anthropic_content` 逐层
   isinstance 判定，正文只认 str，形状不符返回空串
   跳帧续读；三格式共用 `_extract_stream`（坏 JSON
   跳帧，网络异常不吸收）。合法帧逐字不变。
2. **流式总量预算**：`_bounded` 按
   `max_chars * 4 + 1024` 截断增量流并停读上游
   （生成器关闭经 ApiClient 的 with 关闭响应）；
   用例截到 max_chars 的结果不变，正常超写不受影响。
3. **版本解析有界**：只认 ASCII 数字；数字段去前导零
   后超 9 位钳到 10^9；只看前三段；prerelease 标识符
   至多 32 个，数值标识符按去前导零长度+字典序精确
   比较、不做 int() 转换。远端版本文本另设形状门
   （≤128、无空白/控制/路径字符），不合门按无可用
   版本处理（API 续试下一候选、manifest 拒绝该份）。
4. **资产清洗单点** `_parse_assets`（API 与 manifest
   共用）：名称只认 ≤512 的 str、URL 只认 ≤4096 的
   str（否则空串）、至多 64 条；发布说明截到 128 Ki
   字符。合法资产逐字不变。直链 tag/资产名各作单个
   路径段 `quote(safe="")`。

## 验证

- 收口测试 11 则（`tests/test_adr702_remote_shape_closure.py`）：
  三格式毒化帧跳过续读、总量预算单帧/跨帧、巨型段钳制、
  非 ASCII 数字、巨型 prerelease 数值精确比较、毒化 tag
  静默无更新、资产/说明有界、直链引用。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 版本段钳制使两个都超 9 位的段比较相等（按无新版
  处理，安全侧）；非 ASCII 数字版本按 0 段处理。
- LLM 预算截断后丢弃的尾巴不再读，模型超写 4 倍
  以上的部分本就被用例截掉，不影响成文。
- 晴发文等其他远端 JSON 形状、ApiClient.request
  返回形状仍为后续探针候选。
