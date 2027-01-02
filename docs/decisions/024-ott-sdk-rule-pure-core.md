# ADR-024: OTT SDK 抽取第三批——L1 规则纯核心（Phase 3b-part3）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-023 抽出 TOFU 状态机后，3b 剩余批次按纯度顺序下一批是
规则解释器。`integration/ott_rule_interpreter.py` 混了三类代码：
纯判定/纯变换、DNS 与网络行为、子进程与第三方库集成。整文件
一次抽空风险大、语义易漂移；本批只抽第一类，执行管线留后。

## 决策

- 新增 `src/backend/ott_sdk/rule.py`，边界与 trust 相同：仅标准库，
  无 Qt、无应用配置、无网络（含 DNS）、无日志、无 httpx、无
  bs4、无子进程。原实现逐字迁移、语义零改动，公共函数名
  去私有化（`_is_blocked_address` → `is_blocked_address` 等）：
  - 常量：`MAX_TOTAL_ENTRIES` / `DEFAULT_MAX_BYTES` /
    `DEFAULT_MAX_PAGES` / `TOTAL_FETCH_TIMEOUT_S` /
    `CLIENT_API_LEVEL` / `MAX_JSON_DEPTH`；
  - 字面量 IP 拦截：`parse_numeric_ip_literal` /
    `is_blocked_address`（CGNAT 与组播显式拦截、IPv4 映射
    IPv6 显式检查、非点分字面量三种进制）；
  - 规则前置纯判定：`url_allowed_by_permissions`（子域匹配、
    裸域名或完整 URL 条目）、`parse_page_int`（bool 非法、
    抛错吸收为 None）、`declares_content_type`（大小写不敏感）；
  - JSON path 提取：`extract_json_path` / `stringify_value`
   （`$.a.b` / `items[*].title` / `$[0]` 简写，`[*]` 取第一个
    非空结果，列表取第一个非空元素，dict 按
    title/name/text/content/value 顺序取）；
  - 变换管道：`apply_transform` / `apply_transforms_to_entry`
   （仅 trim / replace / truncate；单值函数的 replace 无
    参数位故不生效，生产路径用 entry 版）；
  - JSON 深度守卫：`json_depth_exceeds`（字符串内括号不计
    深度，转义引号不结束字符串）。
- 调用方收敛为薄壳，语义零改动（以原集成测试为凭）：
  `integration/ott_rule_interpreter.py` 删除上述定义，改用
  ott_sdk.rule 公共名；仅保留一个兼容别名
  `_json_depth_exceeds = json_depth_exceeds`，因为
  `tests/test_ott_rule_interpreter.py` 仍从本模块导入该私有
  名；其余私有实现无外部导入，全部改用公共名。
- 新增 `tests/test_ott_sdk_rule.py`（17 条纯函数测试，覆盖
  全部不变式与一处薄壳同一对象断言）；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动，
  目标测试 136 passed，失败 2 条与
  `hidden_files/fail_after.txt` 基线逐项相同（既有环境性失败，
  原代码同样失败，已实地复核）。

## 不做

- `validate_url` 未动：域名分支依赖 DNS 解析，是网络行为而非
  纯判定；它复用本机的字面量 IP 拦截。
- `_resolve_host` / `_url_dns_failed` / `_pin_url` 未动：DNS 与
  请求时重解析，属网络层。
- 正则提取（regex_worker 子进程，ReDoS 防护）与 CSS 提取
  （bs4）未动：均非纯函数。
- `OttRuleInterpreter` 执行管线未动：httpx 抓取、DSL steps
  求值、`normalize_summary` 与 `fetched_at` 拼装、entry 构建
  （含 entry_id / revision_id 派生）留待统一执行管线批次；
  快照/目录读取模型在更后批次。
- mini-client 验收标准尚未达成：本批只有 manifest 核心 +
  TOFU 决策 + 规则纯核心，不宣称 SDK 可用。
