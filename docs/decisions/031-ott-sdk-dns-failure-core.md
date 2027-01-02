# ADR-031: OTT SDK 抽取第十批——DNS 失败归因纯核心（Phase 3b-part10）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-030 曾把 `_url_dns_failed` 整体留在解释器，理由是其判定含
调用点上下文（区分“配置非法 []”与“域名暂时解析失败 None”）。
复查后发现该函数实际分两段：纯分类段（判定一条 URL 是否属于
“域名暂时解析失败”候选）与 DNS 解析段（对候选 host 再做一次
`_resolve_host`）。纯分类段全程不碰网络，是纯字符串/地址判定，
可以抽出；解析段仍非纯函数，不动。

## 决策

- 新增 `src/backend/ott_sdk/url.py` 的 `dns_failure_host(url) -> str | None`
  （边界不变：仅标准库，无 Qt、无网络、无日志、无 httpx）：
  - 属于候选时返回待解析的 hostname，调用方解析后解析失败即
    原 `_url_dns_failed` 返回 True；
  - 不属于时返回 None，调用方不再解析——非字符串/空串/
    `urlparse` 抛错、scheme 非 http/https、host 为空/含 `%`/
    含非 ASCII、字面量 IP（`ipaddress` 本体可解析）均返回 None。
- 调用方收敛为薄壳，语义零改动：解释器的 `_url_dns_failed` 改为
  “`hostname = dns_failure_host(url)`；None → False；否则
  `not _resolve_host(hostname)`”；`ipaddress` 与 `urlparse` 导入
  随之从解释器移除（解释器内已无其他使用者）。
- 新增测试补进 `tests/test_ott_sdk_url.py`（part10 小节，3 条纯函数
  测试，不引解释器、不做 DNS 解析）：域名候选与端口/大小写、
  非候选输入（非字符串/空串/非 http(s)/无 host）、混淆 host 与
  字面量 IP 非候选、非点分字面量仍进 DNS 段；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 不 strip：原实现直接 `urlparse(url)`，前导空白会使 scheme 为空
  而落入非候选；与 `classify_url` 的 strip 口径不同，各自保留。
- host 判定只用 `ipaddress.ip_address` 本体，不走
  `parse_numeric_ip_literal`：非点分字面量（如 2130706433）在原
  实现里 `ip_address` 判失败，仍进 DNS 段（由解析定生死）。
- 返回的 hostname 就是 `parsed.hostname` 本身（自带小写化，不做
  去尾点归一化），传给 `_resolve_host` 的值与原实现一致。

## 不做

- DNS 解析本身（`_resolve_host`）未动：网络行为，仍在解释器。
- 抓取循环、DSL 求值、正则子进程/bs4 执行、entry 时间戳拼装
  未动：属执行层或非纯函数；解释器至此只剩网络/子进程/bs4
  集成与执行管线，3b 的纯核心抽取基本收尾，下一批再评估
  是否还有可抽的纯段或宣告 3b 完成。
