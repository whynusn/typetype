# ADR-026: OTT SDK 抽取第五批——统一执行门控（Phase 3b-part5）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-025 抽出执行管线纯构件后，3b 剩余批次是“校验 → 确认
（TOFU）→ 受限执行”串成单一序列对象与快照/目录读取模型。
本批做前者中规则级的一半：把 `OttRuleInterpreter.list_entries`
前置的纯门控串成单一对象。一次串整条链风险在两处：
URL 段含 DNS（网络层，不可纯化），请求体段含 DSL 求值
（执行层，不可纯化）；且原顺序中 URL 段插在形态与权限
之间、请求体段插在 Content-Type 与分页之间——任何把纯段
提前到 URL 段之前的做法都会改变 DNS 失败返回 None 还是 []
的分支（联邦据此计刷新失败），不可接受。

## 决策

- 新增 `src/backend/ott_sdk/execution.py`，边界与 pipeline 相同：
  仅标准库，无 Qt、无应用配置、无网络（含 DNS）、无日志、
  无 httpx、无 bs4、无子进程、无 DSL 求值。
- `RuleExecutionPlan`（纯决策记录，调用方视为只读）持有四段
  纯决策：`shape_reason`（形态原因码）、`url_template`、
  `permissions_ok`、`requires_content_type` /
  `content_type_ok`、`pagination`（`PaginationPlan | None`）；
  `rejection_reason()` 只汇总纯段的首个拒绝（形态 → 权限 →
  Content-Type → 分页），不含 URL 与请求体段，不得用它
  一次性替代整条前置链。
- `plan_rule_execution(rule, api_level, max_pages)` 对任何 JSON
  形态输入不抛异常：形态已拒绝的规则返回回落默认值，调用方
  必须先停在形态段（原实现同样在形态段直接返回，不会走到
  后段）；permissions 取值口径为原实现 `rule.get("permissions")
  or {}`，URL 非字符串时按空 host 计（原实现 URL 段已先拒绝
  非字符串 URL，权限段不可达，故不改变可达语义）；
  Content-Type 段口径为原实现（steps 非 None 或 request 含
  body 键时才要求声明，大小写不敏感，请求头非 dict 按无声明
  计）；分页段口径与 pipeline.plan_pagination 一致。
- 调用方收敛为薄壳，语义零改动：`integration/
  ott_rule_interpreter.py` 的 `list_entries` 仍按原顺序逐段
  消费——形态（plan）→ URL（validate_url，DNS 段）→ 权限
  （plan）→ Content-Type（plan）→ 请求体求值（DSL 段）→
  分页（plan）；各段返回值（[] / None）与原实现逐段一致，
  方法/请求头归一化仍走 pipeline 函数（不在 plan 内重复）。
- 新增 `tests/test_ott_sdk_execution.py`（14 条纯函数测试，
  覆盖四段决策、段间优先级与回落默认值）；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动，
  目标测试中除基线 2 条既有环境性失败外全部通过。

## 不做

- TOFU 确认不进本机：manifest 级信任决策在 ott_sdk.trust，
  规则执行的前提是订阅已通过信任门，调用方在构造解释器
  之前已完成该段，不在此重复判定。
- URL 校验、DNS pin、DSL 求值、抓取、抓取循环未动：
  均属网络层或执行层，仍在解释器。
- 快照/目录读取模型未动：是 3b 下一批。
- 本轮 ruff 告警中解释器文件的 3 条为 HEAD 已有旧代码
  （bs4 裸 `except Exception`、导入块排序、`timezone.utc`），
  与本批改动无关；新增文件 ruff check/format 干净。

## 验证

- 目标测试：`test_ott_sdk_execution.py` 14 passed；
  `test_ott_rule_interpreter.py` 等 SDK 相关目标测试共
  159 passed，失败 2 条与
  `hidden_files/fail_after.txt` 基线逐项相同（既有环境性失败）。
- 全量测试见提交信息（须与基线逐项比对，新增失败为零）。
