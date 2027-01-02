# ADR-681: 历史记录/totals 值域收口——读回不归一化不等于可信

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/safe_numbers.py`（值域单点）、
> `application/gateways/typing_history_gateway.py`、
> `application/gateways/typing_totals_gateway.py`、
> `integration/json_typing_totals_store.py`
> 前置：ADR-660 非有限数、ADR-662 JSON 值域、ADR-673 损坏隔离、
> ADR-679 JSON store 合并、ADR-680 字符统计值域。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （修复在未推积压内），无新评审；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..e3b6b87 + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证历史记录的归一化只长在写路径上，读路径原样透传，
元素级毒化一旦落盘永久崩溃且不自愈（与 ADR-680 修的字符
统计同族，唯独 history/totals 没收）：

- **非 dict 记录**：`{"records":[123]}` 让 `get_summary()` /
  `get_trend()` 抛 `AttributeError`；append 正常记录成功，
  但毒记录原样保留在文件中，之后仍崩，只能手删文件。
- **超大计数**：`charNum=10**400`（合法 JSON 整数，未超
  4300 位上限）过 `_safe_int`（只有下限 0），聚合正确率
  除法 `OverflowError` 崩 summary 与 trend。
- **inf 指标**：`speed/time/keyAccuracy=Infinity`（或
  `1e999`）聚合守卫 `isinstance and >= 0` 放行，平均速度/
  总耗时变 inf 直达 bridge/QML；`speed=1e308` 两条求和
  同样溢出 inf。
- **类型毒化字符串**：`date`/`scoreText`/`slowChars` 只做
  `or` 兜底不查类型，dict/list/超长字符串原样落盘并经
  `get_records` 喂 QML；孤立代理字符串写盘 UTF-8 编码崩。
- **条数不裁**：`max_records=2000` 只在 append 时裁，读回
  10 万条毒文件时 9 个 summary 属性各重读解析一遍，
  实测共耗约 9 秒；负 `limit` 切片返回近乎全表。
- **totals 同病**：`total_chars=10**400` 读回无上限、
  `record_session` 后仍是 401 位数永不自愈；`daily` 键
  不验格式，实测 5 万个垃圾键保存后全部保留、每次 load
  全量归一化加整份重写。

毒化来源现实：手改/同步冲突合并出的合法 JSON、旧版本或
第三方工具写的文件。ADR-673 隔离只覆盖 JSON 损坏与顶层
类型错，元素级毒化不在内。

## 决策

- **值域单点**（`safe_numbers.py`）：`MAX_SAFE_COUNT =
  10**15`（与 ADR-680 同口径，2000 条求和仍在 float 精确
  整数与 Qt int64 内）、`MAX_SAFE_METRIC = 10**12`；
  `clamp_count` 钳到 [0, 上限]（非法/非有限/负数回 0），
  `clamp_metric` 钳到 ±上限（非有限回 0，负值保留
  ADR-379 显示侧兜底口径）。
- **读写同路净化**：`_load_normalized` 对每条记录做与
  append 写入同口径的值域/类型净化——非 dict 丢弃、计数/
  指标过值域、字符串查类型+截断+剔除孤立代理、
  `slowChars` 查 [字, 秒] 形态（扫描上限 1000、结果上限
  100，tuple 条目保形）、未知键只保留有界标量（前向兼容，
  嵌套丢弃）；读回即裁到 `max_records`。读路径保留缺失
  语义：缺失/非法/非有限的指标键保持缺失（聚合「只收有效
  值」，填 0 会把缺失场次算进均值分母——首轮全量 13 处
  均值口径失败实证），`date` 缺失不伪造到今天污染趋势；
  新记录仍补全字段并填当前时间。
  下一次 append 经 ADR-679 三方合并把净化结果落盘，文件
  自愈；纯读不回写。
- **totals 同口径**：计数与增量同过 `clamp_count`、求和
  饱和封顶；`daily` 键只认规范 ISO 日期（真实日期回比，
  周日期变体拒绝），条数上限 3660（与 ADR-677 日展开
  上限同口径，超限保留最近日期）；store 合并 `_count`
  同步值域，毒化大数不经合并复活。

## 验证

- 新增 `tests/test_adr681_history_totals_value_domain.py`
  12 则：值域钳制、非 dict 丢弃、超大计数/速度 summary 与
  trend 有限、inf 耗时/键准不毒化、类型毒化字符串与
  slowChars 净化、未知标量保留/嵌套丢弃、读回裁条数与
  负 limit、缺失/非法指标不进均值分母、append 净化且
  文件自愈、totals 封顶与垃圾
  daily 键剔除、增量封顶。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（本阶段无截图）。

## 已知局限

- 上限是防毒化饱和封顶，不是业务配额：真实单场计数/速度
  永不触及；触及即饱和。
- 纯读不回写：毒化文件要到下一次 append/record_session
  才落盘自愈，读侧每次净化的成本由条数上限封住。
- `date` 只查类型与长度不解析格式——趋势解析对垃圾值
  只是不命中，不崩（与 ADR-680 last_seen 同口径）。
- 磁盘满时 append 仍抛错且 totals 可能已先落盘（探针
  附带发现）：保存失败降级不在本轮口径内，留作后续候选。
