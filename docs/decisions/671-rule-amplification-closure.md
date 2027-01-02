# ADR-671: L1 规则执行放大收口——规则字节数不等于执行成本

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `ott_sdk/limits.py`（规则上限单点续）+
> `ott_sdk/pipeline.py`（`check_rule_shape`）、
> `ott_sdk/rule.py`（JSON path / 变换）、
> `integration/ott_rule_interpreter.py`（CSS / 提取预算）
> 前置：ADR-670 明示局限「rule 内嵌对象仍只受字节上限
> 约束」；本轮收该面。开轮查 CI：typetype PR #55 远端仍
> 75e2d28，三平台红为已知（ADR-648 已修、ADR-640–670
> 未推）；voyager SSH Connection closed，待推积压不变
> （typetype 75e2d28..1ddc33e + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实测三条放大链，全部在既有字节上限之内：

- **replace 指数膨胀**：`transform: ["replace"]×20` +
  `replace: {"a": "aa"}`，1000 字正文变 1,048,576,000
  字、耗时 17.6s。`str.replace` 先物化整个结果，事后
  查长度挡不住；transform 条数、replace 条数均无上限。
- **CSS 逐字段重解析**：`extract_fields` 每字段调一次
  `_extract_css_selector`，每次整页 `BeautifulSoup`
  解析。66KB HTML × 50 个 CSS 字段实测 2.5s/条目，
  字段数无上限；选择器在宿主进程执行（soupsieve），
  不像正则有子进程超时兜底，长度亦无上限。
- **提取调用放大**：正则每字段每条目起一个子进程，
  64+ 字段 × 1000 条目（条目上限）即数万次子进程；
  JSON path `[*]` 嵌套在全空结果时组合探索，段数与
  通配数无上限。此外内嵌类型非法（extract 值非 str、
  replace 非 dict、transform 非 list）不在形态校验内，
  执行中途抛 `AttributeError` 穿透刷新。

## 决策

- **上限单点续** `ott_sdk/limits.py`：extract 字段 64 /
  spec 10,000 字 / CSS 选择器 1,024 字 / transform 32 /
  replace 256 条 × 16,384 字 / headers 64 条 × 8,192 字 /
  JSON path 64 段、8 通配。合法规则每条目个位数字段，
  上限留足余量。
- **超限整条拒绝**：`check_rule_shape` 新增
  `rule_too_large` 原因码，内嵌类型非法归
  `bad_request_or_extract`；与 ADR-670 信任集合口径
  一致——静默截断字段会产出残缺 entry 且无从察觉，
  失败必须可见。直调方纵深防御：`extract_fields`
  超限回 `{}`、非 str spec 回空串、变换条数封顶。
- **replace 膨胀守卫** `limits.replace_bounded`：按
  出现次数预估结果长度，超 2,000,000 字（抓取上限
  1 MiB 的一倍余量）且不缩短时跳过本次替换，不截断
  正文；空 `old` 按 `len+1` 个间隙预估；已超上限的
  值允许缩短型替换，清理型 replace 不被误伤。
- **CSS 同条目只解析一次**：`extract_fields` 内
  soup 缓存按 HTML 字符串共享，缓存不跨条目保留；
  选择器超 1,024 字回空串。
- **单次执行提取预算**：`list_entries` 跨页累计正则
  子进程 ≤4,000、CSS ≤20,000 次，超预算字段回空串；
  条目上限 1000 内合法规则（个位数字段）不受影响。

## 已知局限

- 预算超限字段回空串而非整条拒绝：预算在执行中途才
  触发，整条拒绝会丢已抓条目；空字段使该条目
  content 为空、被下游自然过滤，属可见降级。
- CSS 解析本身仍在宿主进程：单次解析成本由抓取
  1 MiB 上限与选择器长度上限共同约束，未做子进程
  隔离（与正则不同，bs4 无已知指数级构造面）。
- open-typing-texts schema 未同步规则上限：与
  ADR-670 同口径，客户端防御面先行，契约同步留待
  跨仓轮次。

## 验证

- 新增 `tests/test_adr671_rule_amplification_closure.py`
  9 则：replace 预估守卫（恰达/超限/空 old/缩短放行）、
  指数膨胀封顶、直调条数封顶、shape 超限拒绝与恰达
  放行、内嵌类型非法拒绝、extract 超限与坏 spec、
  CSS 长度帽与共享解析、提取预算、JSON path 段数与
  通配帽。
- 无界面变化（规则执行层收口，QML 无改动）。
