# ADR-027: OTT SDK 抽取第六批——快照目录读取模型（Phase 3b-part6）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-026 抽出统一执行门控后，3b 剩余批次只剩“快照/目录读取
模型”。“进入开源文库先看已存快照”这一读路径的纯部分散在两处：
`application/services/snapshot_catalog_service.py`（可见性、
freshness 装饰、相对时间、孤儿清理）与
`integration/entry_snapshot_store.py`（`list` / `list_all` 排序）。
一次抽整条读写链风险在两处：物化与指纹是写路径（联邦抓取结果
落盘、captured_at 推进规则），策略到期判定 `_is_due` 读状态存储
与用户覆盖（配置层），均不可纯化；且 `_purge_unsubscribed`
的副作用（删目录）必须留在调用方，不可进纯函数。

## 决策

- 新增 `src/backend/ott_sdk/snapshot.py`，边界与 pipeline 相同：
  仅标准库，无 Qt、无网络、无磁盘 IO、无应用配置、无日志。
  它不 import `integration/refresh_policy.py`，策略口径以函数内
  复现（非法模式 → on_demand、非整数或负 interval → 0、static →
  next_refresh_at 为 None），保持 ott_sdk 可独立引用。
- 五个纯函数，口径与原实现逐项一致：
  - `relative_time(seconds)`：原 `_relative_time`（负值按 0 计，
    <60 秒「刚刚」，整分钟/整小时/整天三档）。
  - `sort_snapshots(entries)`：原 `list` / `list_all` 排序
    （captured_at 倒序、同值 entry_id 倒序，缺失按 0.0 / "" 计；
    返回新列表）。
  - `is_snapshot_visible(snap, blocked_hashes, repo_states)`：原
    `_is_visible`（屏蔽清单命中隐藏；repo_states 为 None 或快照无
    归属 url 时保守显示；订阅段已知但归属不在其中时按未启用计
    而隐藏；L3 脚本源仅仓库 verified 时可见）。
  - `decorate_snapshot(entry, now)`：原 `_decorate`（captured /
    checked 非数值时跳过对应段；interval 段 freshness 为
    next_refresh_at > now 时 fresh 否则 stale，等于 now 即 stale；
    on_demand 段为 on_demand，其余为 fresh；checked_without_change
    阈值为 checked >= captured + 1.0；不改动入参）。
  - `unsubscribed_authorities(snaps, repo_states)`：原
    `_purge_unsubscribed` 的 doomed 集（归属 url 去尾斜杠后不在
    配置订阅中即孤儿；无配置时为空集；缺 authority 的快照仍进
    集，调用方清目录时再排除 ""，与原行为一致）。
- 调用方收敛为薄壳，语义零改动：目录服务的 `_is_visible` /
  `_purge_unsubscribed` / `_decorate` 与 `_relative_time`（保留为
  转发，防外部 import 断裂）委托纯函数，删目录与视图过滤的调用
  顺序不变；存储层的 `list` / `list_all` 只把排序换成
  `sort_snapshots`，磁盘遍历与原子写不动。
- 新增 `tests/test_ott_sdk_snapshot.py`（13 条纯函数测试，覆盖
  相对时间边界、排序与同值 tiebreak、可见性四段、freshness 三
  模式与 stale 边界、checked 阈值、孤儿集与 "" 口径）；
  `tests/test_snapshot_catalog_service.py` 与
  `tests/test_entry_snapshot_store.py` 等原集成测试零改动。

## 有意的微小偏离（仅畸形输入）

- `sort_snapshots` 对非数值 `captured_at`（如字符串）按缺失
  0.0 计、对非字符串 `entry_id` 先转字符串再比：原实现直接以
  原值排序，混合类型会在此抛 TypeError；读路径把畸形值按缺失计
  后排序结果有定义且不崩溃。合法快照（数值 captured_at、字符串
  entry_id）的排序与原实现逐项一致，由新测试与原集成测试共同锁定。
- `is_snapshot_visible` 对 `repo_states` 的键再做一次去尾斜杠
  归一化：原调用方 `_repo_states` 已去尾斜杠，归一化后结果不变，
  直接传原始配置字典亦可。

## 不做

- 物化与指纹（`_materialize_authority` / `_content_fingerprint` /
  `_next_captured_at`）未动：写路径，含联邦抓取与落盘。
- 策略到期判定 `_is_due` 与调度（`scheduled_tick` /
  `due_for_refresh`）未动：读状态存储与用户覆盖，属配置层与
  存储层。
- 快照存储的磁盘布局、原子写、prune 规则未动。
- 本轮 ruff 告警中服务文件的 4 条 UP037（quoted annotation）与
  存储文件的 1 条 SIM201（`not path.suffix == ".json"`）均为 HEAD
  已有旧代码，与本批改动无关；新增文件 ruff check/format 干净。

## 验证

- 目标测试：`test_ott_sdk_snapshot.py` 13 passed；
  快照目录服务 + 存储 + 执行门控 + 规则解释器目标测试共 162
  passed，失败 2 条与
  `hidden_files/fail_after.txt` 基线逐项相同（既有环境性失败）。
- 全量测试见提交信息（须与基线逐项比对，新增失败为零）。
