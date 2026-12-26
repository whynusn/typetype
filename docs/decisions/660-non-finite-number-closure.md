# ADR-660: 非有限数收口——外部数值转换单点

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/safe_numbers.py`
> （新单点）、config / gateways / integration stores / wenlai /
> bridge / coordinator / char_stats 面迁移、`ott_sdk` 零依赖内联
> 同口径（rule / script_gate / manifest / pipeline / dsl_encode /
> snapshot_materialize / snapshot_schedule）
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （ADR-648 已修、ADR-640–659 未推）；Copilot 评审因配额未能
> 评审，无可处理意见；texts / hub 公开 API 限流查不到；
> voyager SSH Connection closed，待推积压不变（typetype
> 75e2d28..f1865a6 + 本轮、hub c525c27..f2fb7b6）。

## 背景

Python 的 `json` 默认接受非标准的 `NaN` / `Infinity` 常量，合法
JSON 数字 `1e999` 也溢出成 `inf`；QML/JS 数字同理能算出
`Infinity` / `NaN`。此前各处 `_safe_int` / `_safe_float` 只捕
`(TypeError, ValueError)`，两类后果：

1. **崩溃**：`int(inf)` 抛 `OverflowError`，不在捕获内。配置含
   `1e999` 时 `RuntimeConfig._from_dict` 直接抛错、启动即崩
   （探针实证）；同形态散布历史/总量网关、晴发文、bridge 分段
   参数、OTT 分页整数 / 脚本 API level / endpoint priority、
   目录条目 `_int`、源状态连续失败计数、更新进度回调等十余处。
   超大 int（`10**400`）转 float 同样溢出：字符统计快照导入的
   `_is_number` 守卫本身先崩，历史趋势 `float(_safe_int(...))`
   亦然。
2. **毒化**：`float` 路径把 NaN/inf 原样放行。NaN 比较恒假使
   钳制失效（`WeakPracticeConfig.seed=NaN` 原样保留、AI
   `timeout=NaN` 穿过 `< 5` 钳制、`_safe_bool(NaN)` 读成
   True）；inf 耗时毒化历史总耗时；NaN 时间戳让快照调度
   `checked + interval <= now` 恒假、目录永不到期；NaN 权重
   签名永不相等使弱字缓存恒 miss 且毒化 SQL 排序；毒值经
   `json.dumps` 写回非标准 JSON，在文件里永久驻留。

## 决定

1. **单点**（`utils/safe_numbers.py`，叶子模块任何层可导入）：
   `finite_int` / `finite_float`（`None`/空串回 default；bool 按
   既有口径转 1/0；字符串解析后非有限回 default；超大 int 转
   float 溢出回 default；任意精度 int 本身不钳制，保留弱练习
   种子上限不钳制语义）、`clamp_finite_int`（±inf 贴最近边界、
   NaN/非法回 default，保留旧 `min/max` 钳制的贴边行为）、
   `is_finite_number`（排除 bool、超大 int 不抛异常）。
2. **迁移**：config 的 `_safe_int/_safe_float/_safe_bool` 与各
   dataclass `__post_init__` 范围校验、历史/总量网关、历史
   store、晴发文、源状态 store、bridge 与 coordinator 的 QML
   数值参数、字符统计权重与快照 `_is_number`、目录条目 `_int`
   （叶子 DTO 内联 `math.isfinite`）、更新进度与 char_stats
   adapter 十处转换 handler 补 `OverflowError`。历史趋势
   `float(_safe_int(...))` 36 处改 `finite_float`。
3. **ott_sdk 零依赖内联同口径**（不得导入 utils）：rule /
   script_gate / manifest 的 `int()` 捕获补 `OverflowError`；
   pipeline 请求体与 DSL `json_encode` 用 `allow_nan=False`
   拒绝产出非标准 JSON，DSL `json_decode` 以
   `parse_float`/`parse_constant` 钩子拒绝 NaN/Infinity/溢出
   浮点进入求值；快照调度/物化的时间戳非有限按缺失/回 now。
4. **AST 盘点锁死**：`int()`/`float()` 转换的 except 必须含
   `OverflowError`（或走单点），新代码回潮即红。

## 已知局限

- manifest canonical JSON 哈希/验签仍用默认 `json.dumps`
  （含 NaN 的原始 manifest 哈希为含 `NaN` 字面量的串）：改
  `allow_nan=False` 会改变签名兼容口径，属协议层决策，留作
  后续；归一化后的数值字段已有限。
- 本地文件 `json.load` 不在入口拒绝 NaN/Infinity 常量：字段级
  回默认比整文件判损坏（丢全部设置）更温和，`1e999` 也不走
  `parse_constant`，入口拒绝本就不完整。
- 内部计算产生的 inf 哨兵（如 `peak_code_length = inf`）是
  有意设计，不在本轮口径内；其落盘/展示路径此前已归一。

## 影响

- 配置/历史/状态文件含 NaN、Infinity、1e999 或超大 int 时
  逐字段回默认，不再崩启动、不再毒化比较/排序/调度；远端
  manifest/规则/脚本声明的毒数值逐项回退或拒绝。正常有限
  数值行为零变化（bool、截断、贴边钳制语义保留）。
- 22 则收口测试（`tests/test_adr660_non_finite_numbers.py`）
  锁死单点口径、各迁移面与 AST 盘点。
- 无界面变化，不附截图。
