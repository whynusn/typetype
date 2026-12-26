# ADR-744: 哈希随机化预检——跨进程顺序/摘要确定性门禁

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740/741/742/743）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–743 修复全在本地待推。本轮补前五轮未覆盖的一面：
> 哈希随机化。

## 背景（实证）

- CPython 默认对 str/bytes 启用哈希随机化：`PYTHONHASHSEED`
  每进程随机，CI 每次运行、用户每次启动种子都不同。set
  迭代顺序与裸 `hash()` 值随种子漂移；本地与 CI 此前从未
  固定或变换种子跑过全量，顺序依赖只会在远端偶发红，或在
  用户机器上表现为签名/校验材料跨进程对不上。
- 静态盘点干净：产品代码（src/scripts/tools/main.py）裸
  `hash()` 0 处；签名/校验 canonical JSON 四站点
  （ott_sdk/manifest、ott_sdk/endorsements、
  ott_sdk/snapshot_materialize、integration/update_checker）
  全部 `sort_keys=True`；背书汇总 `verified_endorsers` 已
  `sorted`；`char_daily_transfer` 校验和先按 (day, char)
  排序再序列化。口径干净但此前无门禁防回潮。
- 行为实证：子进程以 `PYTHONHASHSEED=0/1/42` 各算同一份
  键序打乱的 manifest 与背书载荷，`manifest_hash` 与
  `endorsement_message_bytes` 三种子逐字相同。探针同时
  证明行为锁的盲区：临时去掉 endorsements 的 `sort_keys`
  后行为锁仍绿（payload dict 插入顺序固定），必须靠静态
  门禁钉住——两层缺一不可。

## 决策

- 三则门禁进 `tests/test_ci_platform_closure.py`（21 → 24
  则），扫描为空也红：
  1. AST 扫产品代码禁用裸 `hash()`（属性形不管）——持久化
     摘要一律走 hashlib；
  2. 四处 canonical JSON 站点每处 `json.dumps` 必须钉
     `sort_keys=True`，站点消失也红；
  3. 跨种子行为锁：子进程种子 0/1/42 下 manifest_hash 与
     背书消息字节恒等。
- 门禁探针验证：临时植入 `hash("x")` 并去掉一处
  `sort_keys`，前两则静态门禁逐一报红，移除后恢复全绿。
- 全量以 `PYTHONHASHSEED=12345` 异种子单进程跑通，作为
  本轮全量验证（见提交信息计数）：顺序依赖面在非默认种子
  下无一例发作。

## 影响

- 产品代码零改动，界面无可见变化，无截图。后续任何人把
  裸 `hash()` 或无序 canonical JSON 带回产品代码，本地
  即红，不等 CI 偶发或用户机器发作。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；三仓积压
  待推不变（typetype 本轮提交、texts `4d58bff`、hub
  `e6e7c38`）；hub verify 无签名维持治理例外。
