# ADR-700: 条目快照读回信封值域收口——时间戳/策略/身份清洗单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/snapshot.py`（清洗单点 + 读模型防御）、
> `ott_sdk/snapshot_store.py`（到期/prune/checked_at 解析）、
> `ott_sdk/refresh_policy.py`（mode/interval 值域）、
> `integration/entry_snapshot_store.py`（读出口）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），Copilot 仅 COMMENTED；
> voyager SSH 连接关闭，待推积压不变，下轮先补推。

## 背景

ADR-698/699 收口了分片进度文件的读回值域，但条目快照
（开源文库物化缓存）读回仍原样直用。探针实测单字段毒化：

- `captured_at=10**400`：`list_all` 排序与
  `decorate_snapshot` 抛 OverflowError——进文库先排序
  就崩，刷新自愈路径根本走不到，毒化永久驻留。
- `refresh_policy.mode` 为 list：frozenset 成员判定本身
  抛 TypeError（`due_for_refresh`/decorate 同型）；
  `interval_seconds=10**400` 让 captured+interval 溢出。
- `content_hash`/`_authority` 为 list：
  `is_snapshot_visible` 集合判定抛 TypeError；
  `entry_id` 为 list 让 `prune_stale` 抛错。
- `captured_at=NaN` 不崩但 `next_refresh_at=nan` 直达
  QML；`content` 为 list 时载入面以真值判定命中快照，
  list 正文冒充可载入。`build_snapshot_payload` 还把
  entry 自带毒化 `last_checked_at` 经展开写回驻留。

## 决策

1. **清洗单点** `ott_sdk.snapshot.sanitize_snapshot_entry`：
   合法快照逐字不变（含键序）；时间戳只认有限 epoch 秒
   （9999 年内，非 bool），非法丢键（排序/装饰按缺失计）；
   `refresh_policy`/`_refresh_policy` 归一枚举 mode +
   interval 钳 [0, 366 天]；身份/标题/正文/哈希等字符串
   字段非 str 丢弃；其余字段只留有界标量与标量列表，
   未知嵌套结构丢弃（同 ADR-699 落盘口径）。
2. **读出口统一**：`EntrySnapshotStore.get`（list/list_all
   经 get）与 `due_for_refresh` 遍历统一过清洗。
3. **纯函数第二道防御**（直调方同口径）：decorate/sort/
   visible/unsubscribed、snapshot_store 的 due/prune/
   checked_at 解析、RefreshPolicy 的 mode/interval 全部
   有限性 + 类型判定，不可哈希值不再让枚举判定本身抛错；
   payload 不再写回毒化 checked_at。

## 验证

- 收口测试 6 则（`tests/test_adr700_snapshot_envelope_closure.py`）：
  合法逐字不变、毒化信封形状、纯函数毒化不崩、策略值域、
  payload 不驻留、store 读出口清洗。
- 旧断言同步 1 则（snapshot_store 非数值 checked_at
  由「保留原值」改「不写回」，ADR-700 口径）。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 清洗只在读出口，下一次物化保存时毒化值才被覆盖自愈；
  不做启动全目录扫描（同 ADR-698/699）。
- 未知嵌套字段读侧丢弃：未来版本新增嵌套字段在旧版本
  读-改-写时丢失，与既有落盘口径一致。
- slice_metrics_prefs / source_status 读回同型透传
  （探针候选 4）留作后续轮次。
