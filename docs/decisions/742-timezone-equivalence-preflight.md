# ADR-742: 时区等价预检——UTC 环境测不出的日期边界面收口

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740/741）。PR #55
> 远端 head `8d1a345` 未变、voyager 不在线，ADR-726–741
> 修复全在本地待推。本轮补前三轮未覆盖的一面：时区。

## 背景（逐面实测）

- CI 三平台 runner 与本地 VM 全部是 UTC；用户机器是
  CST（UTC+8）。产品有两条时间口径：日键/历史日期走
  本地时间（`date.today()` / `datetime.now()` 朴素
  本地，共 26 处），协议时间戳与 manifest 过期判定走
  带时区 UTC（`datetime.now(timezone.utc)`，7 处）。
  两条口径在 UTC 环境重合——混用在 CI 与本地全绿，
  只在用户机器上差一天，且每天只错几小时窗口。
- 实证而非推测：`TZ=Pacific/Kiritimati`（UTC+14，
  全球最东）与 `TZ=America/New_York`（UTC−5，含 DST
  规则）各跑一遍单进程全量，均为 14776 passed /
  0 failed。现有代码与测试在两个时区极端下无日期
  边界失败——口径目前干净，但此前没有任何门禁防
  回潮，异时区全量也不在常规流程里。
- 静态盘点三条最容易把 UTC 口径漏进本地日键的路径，
  现状均为 0 处：`datetime.utcnow/utcfromtimestamp`
  （朴素 UTC 冒充本地，3.12 起弃用）、
  `time.gmtime/localtime/mktime`（gmtime 与
  localtime 只差一字母）、SQLite `date('now')` /
  `CURRENT_TIMESTAMP`（恒 UTC，CST 用户 0–8 点的
  数据会落到前一天）。

## 决策

- 三则门禁进 `tests/test_ci_platform_closure.py`
  （14 → 17 则），扫描为空也红：
  1. AST 扫 src/tests/scripts/tools/main.py，禁用
     `utcnow` / `utcfromtimestamp`（属性形与裸名形）；
  2. AST 扫 src/scripts/tools/main.py，禁用
     `gmtime` / `localtime` / `mktime` 日历换算
     （epoch 秒 `time.time/monotonic` 不在此列）；
  3. AST 字符串字面量扫 src，禁用 SQLite UTC 时钟
     （`date/datetime/time/julianday/strftime('now')`
     与 `CURRENT_TIMESTAMP/DATE/TIME`）——时间戳由
     Python 侧按本地口径生成后绑定参数传入。
- 门禁探针验证：临时在 src 植入三类违规，三则门禁
  逐一报红，移除后恢复全绿。
- 产品代码零改动；无界面变化。

## 影响

- 任一 UTC 口径回潮本地即红，不等用户在凌晨踩中。
  异时区全量（双极端）作为本轮实证记录在案；若日后
  新增日期边界逻辑，应重跑至少一遍异时区全量。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；三仓
  积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
