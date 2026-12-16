# ADR-029: OTT SDK 抽取第八批——DNS 结果校验与 HTTP pin 纯核心（Phase 3b-part8）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-028 抽出 URL 纯语法校验后，解释器里剩下的纯部分还有一处
重复：`integration/ott_rule_interpreter.py` 的 `validate_url`
与 `_pin_url` 各有一份相同的循环——“DNS 解析结果逐一做地址
拦截，任一被拦截即拒绝”。另 `_pin_url` 的其余部分（HTTPS
直传、字面量 IP 直传、pin URL 与 Host 头构造）除了解析结果
本身外全程不碰网络。DNS 解析（socket.getaddrinfo）是网络行为，
不可纯化；但“解析结果如何判定、pin 如何构造”可以。

## 决策

- 扩展 `src/backend/ott_sdk/url.py`（边界不变：仅标准库，无
  Qt、无网络、无日志、无 httpx），沿用 classify_url 的两段式
  分工——纯判定先行、DNS 在调用方：
  - `dns_results_allowed(address_texts) -> bool`：原两处循环收敛
    为一处。逐一 `ipaddress.ip_address` 解析，解析失败的条目
    跳过，任一解析成功且被 `is_blocked_address` 拦截即 False，
    其余 True。空列表返回 True——调用方须在调用前自行处理
    “解析失败”（validate_url 拒绝、_pin_url 放弃），空列表
    不代表放行。
  - `prepare_pin(url) -> PinPlan`（frozen dataclass，`kind` /
    `hostname`）：pin 前置判定，不做解析。https → unchanged
    （TLS 证书按域名校验，不 pin）；host 为空 → unchanged；
    字面量 IP → unchanged（判定只用 `ipaddress` 本身，不走
    非点分字面量口径，与原 _pin_url 直判一致，非点分字面量
    仍进 resolve 段）；其余 → resolve，`hostname` 为
    `urlparse` 的 host（原实现传给 `_resolve_host` 的同一值）。
    非字符串/空白/`urlparse` 抛错 → rejected。
  - `build_pinned_url(url, resolved) -> PinOutcome`（frozen
    dataclass，`kind` / `pinned_url` / `host_header`）：给定
    解析结果构造 pin 结果。端口取 `parsed.port`（缺省 http
    80 / https 443）；目标取解析结果首个地址，IPv6 加方括号；
    `netloc` 整体替换为 `{target}:{port}`（userinfo 随替换
    一并丢弃，与原实现一致）；Host 头值为 host 本身（80/443
    端口时）或 `{host}:{port}`（其余端口时）。https / 无 host /
    字面量 IP 单独调用亦返回 unchanged；解析结果为空或任一
    被拦截返回 rejected。
- 调用方收敛为薄壳，语义零改动（除下述仅不可达输入的偏离）：
  解释器的 `validate_url` 域名分支改为“解析失败拒绝 +
  `dns_results_allowed`”；`_pin_url` 改为“prepare_pin 分流
  （unchanged 直传、rejected 放弃）→ 解析 plan.hostname →
  build_pinned_url 分流（rejected 放弃、pinned 时 setdefault
  写入 Host 头）”。
- 新增测试补进 `tests/test_ott_sdk_url.py`（12 条纯函数测试，
  不引解释器、不做 DNS）：解析结果放行/拦截/空列表口径、
  pin 前置判定（https/字面量/域名/非点分字面量/非法输入）、
  pin 构造（首结果、路径与查询保留、IPv6 方括号、非常量端口
  Host 头、直传情形、空或被拦截结果拒绝）；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动。

## 有意的微小偏离（仅不可达输入）

- 原 `_pin_url` 对端口非法的 URL 会在构造 pin URL 时抛
  ValueError；经 `validate_url`（端口非法已拒绝）到达
  `_pin_url` 的 URL 不可能带非法端口，故 SDK 在此把端口解析
  失败归为 rejected，解释器返回 None 而非抛异常——可达语义
  零改动。
- `_url_dns_failed` 未动：它只在 `validate_url` 已拒绝后被调用，
  且其判定含调用点上下文（区分“配置非法 []”与“域名暂时
  解析失败 None”），见 ADR-028；它内部的 `%` / 非 ASCII /
  字面量复核仍保留原样，数值字面量分支亦不随本批改动。

## 不做

- DNS 解析本身未动：`_resolve_host` 与 socket 调用仍在解释器。
- 正则提取（regex_worker 子进程）与 CSS 提取（bs4）未动：非纯函数。
- 抓取循环、DSL 求值、entry 拼装未动：属执行层。

## 验证

- 目标测试：`test_ott_sdk_url.py` 24 passed（含本批新增 12 条）；
  SDK 相关目标测试（rule / pipeline / execution / snapshot /
  trust / manifest / 解释器）共 198 条，196 passed，失败 2 条
  与 `hidden_files/fail_after.txt` 基线一致（既有环境性失败：
  `TestJsonDepthGuard` 两条）。
- 本轮 ruff 告警中解释器文件的 3 条为 HEAD 已有旧代码
  （bs4 裸 `except Exception`、导入块排序、`timezone.utc`，
  对 HEAD 原文件复核同样 3 条）；新增/改动文件 ruff
  check/format 干净。
- 全量测试见提交信息（须与基线逐项比对，新增失败为零）。
