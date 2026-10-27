"""OTT SDK 规则请求 URL 纯语法校验测试（Phase 3b-part7）。

本测试只引 ott_sdk.url（不引解释器，不做网络/DNS）：
classify_url 的 scheme、端口、host 形态、localhost 与字面量
IP 拦截口径必须与原 integration/ott_rule_interpreter.py 的
validate_url 纯语法段逐项一致；域名分支的 DNS 解析本身不在
此列，由解释器目标测试覆盖。Phase 3b-part8 追加
dns_results_allowed / prepare_pin / build_pinned_url：解析结果
校验与 HTTP pin 构造的纯段，调用方只剩 DNS 解析本身。
"""

from src.backend.ott_sdk.url import (
    PinOutcome,
    PinPlan,
    UrlSyntax,
    build_pinned_url,
    classify_url,
    dns_failure_host,
    dns_results_allowed,
    prepare_pin,
)


def _kind(url):
    return classify_url(url).kind


def _allowed(url):
    result = classify_url(url)
    assert result.kind == "literal"
    return result.allowed


# ---------------------------------------------------------------------------
# rejected：scheme / 端口 / host 形态
# ---------------------------------------------------------------------------


def test_rejects_non_string_and_blank():
    assert _kind(None) == "rejected"
    assert _kind("") == "rejected"
    assert _kind("   ") == "rejected"
    assert _kind(123) == "rejected"


def test_rejects_non_http_scheme():
    assert _kind("file:///etc/passwd") == "rejected"
    assert _kind("ftp://example.com/data") == "rejected"
    assert _kind("//example.com/api") == "rejected"


def test_rejects_bad_port():
    assert _kind("http://example.com:8080/api") == "rejected"
    assert _kind("https://example.com:444/api") == "rejected"
    assert _kind("http://example.com:99999/api") == "rejected"
    assert _kind("http://example.com:abc/api") == "rejected"


def test_accepts_default_ports_as_domain():
    assert classify_url("http://example.com:80/api") == UrlSyntax(
        kind="domain", hostname="example.com"
    )
    assert classify_url("https://example.com:443/api") == UrlSyntax(
        kind="domain", hostname="example.com"
    )


def test_rejects_encoded_and_idn_host():
    assert _kind("http://127.0.0.1.%2e/api") == "rejected"
    assert _kind("http://%31%32%37.0.0.1/api") == "rejected"
    assert _kind("http://例え.テスト/api") == "rejected"


def test_rejects_localhost_variants():
    assert _kind("http://localhost/api") == "rejected"
    assert _kind("http://LOCALHOST/api") == "rejected"
    assert _kind("http://localhost./api") == "rejected"
    assert _kind("http://localhost.localdomain/api") == "rejected"


# ---------------------------------------------------------------------------
# literal：字面量 IP 拦截（无 DNS 环节）
# ---------------------------------------------------------------------------


def test_blocked_literal_ipv4():
    assert _allowed("http://127.0.0.1/api") is False
    assert _allowed("http://10.0.0.1/api") is False
    assert _allowed("http://192.168.1.1/api") is False
    assert _allowed("http://172.16.0.1/api") is False
    assert _allowed("http://169.254.169.254/latest/meta-data") is False
    assert _allowed("http://100.64.0.1/api") is False
    assert _allowed("http://224.0.0.1/api") is False


def test_blocked_non_dotted_ipv4_literals():
    # 与原实现一致：十进制 / 十六进制 / 八进制均等价 127.0.0.1
    assert _allowed("http://2130706433/api") is False
    assert _allowed("http://0x7f000001/api") is False
    assert _allowed("http://017700000001/api") is False


def test_blocked_literal_ipv6():
    assert _allowed("http://[::ffff:127.0.0.1]/api") is False
    assert _allowed("http://[::ffff:10.0.0.1]/api") is False
    assert _allowed("http://[0:0:0:0:0:ffff:7f00:1]/api") is False
    assert _allowed("http://[fe80::1]/api") is False
    assert _allowed("http://[::1]/api") is False


def test_allowed_public_literal():
    assert _allowed("http://93.184.216.34/api") is True
    assert _allowed("http://8.8.8.8/api") is True
    assert _allowed("http://[2606:4700:4700::1111]/api") is True


# ---------------------------------------------------------------------------
# domain：归一化 host 交给调用方 DNS 段
# ---------------------------------------------------------------------------


def test_domain_hostname_is_normalized():
    assert classify_url("https://EXAMPLE.COM./api") == UrlSyntax(
        kind="domain", hostname="example.com"
    )
    assert classify_url("  https://api.example.com/api  ") == UrlSyntax(
        kind="domain", hostname="api.example.com"
    )


def test_oversized_numeric_string_falls_through_to_domain():
    # 有意保留的原实现口径：超出 32 位的纯数字串不进字面量分支，
    # ipaddress 亦不认，落入 domain，调用方 DNS 段再定其生死。
    assert classify_url("http://4294967296/api") == UrlSyntax(
        kind="domain", hostname="4294967296"
    )


# ---------------------------------------------------------------------------
# part8：DNS 结果校验（原 validate_url / _pin_url 共用循环）
# ---------------------------------------------------------------------------


def test_dns_results_allow_public_and_skip_unparseable():
    assert dns_results_allowed(["93.184.216.34"]) is True
    assert dns_results_allowed(["93.184.216.34", "2606:4700:4700::1111"]) is True
    # 解析失败的条目原循环跳过，不拦截
    assert dns_results_allowed(["not-an-ip", "93.184.216.34"]) is True


def test_dns_results_reject_any_blocked():
    assert dns_results_allowed(["93.184.216.34", "10.0.0.5"]) is False
    assert dns_results_allowed(["127.0.0.1"]) is False
    assert dns_results_allowed(["::ffff:127.0.0.1"]) is False
    assert dns_results_allowed(["169.254.169.254"]) is False


def test_dns_results_empty_is_true_callers_handle_empty():
    # 空列表 = 调用方“解析失败”分支的前置条件，不由本函数放行：
    # validate_url / _pin_url 均在调用前先判空拒绝/放弃。
    assert dns_results_allowed([]) is True


# ---------------------------------------------------------------------------
# part8：pin 前置判定（不做解析）
# ---------------------------------------------------------------------------


def test_prepare_pin_https_and_literal_need_no_resolution():
    assert prepare_pin("https://example.com/api") == PinPlan(kind="unchanged")
    assert prepare_pin("http://93.184.216.34/api") == PinPlan(kind="unchanged")
    assert prepare_pin("http://127.0.0.1/api") == PinPlan(kind="unchanged")
    assert prepare_pin("http:///api") == PinPlan(kind="unchanged")


def test_prepare_pin_domain_needs_resolution():
    assert prepare_pin("http://example.com/api") == PinPlan(
        kind="resolve", hostname="example.com"
    )
    assert prepare_pin("http://EXAMPLE.COM/api") == PinPlan(
        kind="resolve", hostname="example.com"
    )


def test_prepare_pin_numeric_literal_still_needs_resolution():
    # 与原 _pin_url 的 ip_address 直判一致：非点分字面量不认作
    # 字面量 IP，仍进解析段，由 DNS 结果校验定生死。
    assert prepare_pin("http://2130706433/api") == PinPlan(
        kind="resolve", hostname="2130706433"
    )


def test_prepare_pin_rejects_unparseable():
    assert prepare_pin(None) == PinPlan(kind="rejected")
    assert prepare_pin("") == PinPlan(kind="rejected")
    assert prepare_pin("   ") == PinPlan(kind="rejected")


# ---------------------------------------------------------------------------
# part8：pin 构造（给定解析结果，不做解析）
# ---------------------------------------------------------------------------


def test_build_pinned_url_pins_http_to_first_result():
    outcome = build_pinned_url("http://example.com/api", ["93.184.216.34"])
    assert outcome == PinOutcome(
        kind="pinned",
        pinned_url="http://93.184.216.34:80/api",
        host_header="example.com",
    )


def test_build_pinned_url_preserves_path_and_query():
    outcome = build_pinned_url("http://example.com/a?b=1", ["93.184.216.34", "8.8.8.8"])
    assert outcome.pinned_url == "http://93.184.216.34:80/a?b=1"
    assert outcome.host_header == "example.com"


def test_build_pinned_url_brackets_ipv6_and_keeps_port_in_host():
    outcome = build_pinned_url("http://example.com:8080/api", ["2606:4700:4700::1111"])
    # 8080 非常量端口时 Host 头带端口（原 _pin_url 口径）；
    # 真实调用链中 validate_url 已先拒绝非 80/443 端口。
    assert outcome == PinOutcome(
        kind="pinned",
        pinned_url="http://[2606:4700:4700::1111]:8080/api",
        host_header="example.com:8080",
    )


def test_build_pinned_url_unchanged_cases():
    assert build_pinned_url("https://example.com/api", ["93.184.216.34"]) == (
        PinOutcome(kind="unchanged", pinned_url="https://example.com/api")
    )
    assert build_pinned_url("http://93.184.216.34/api", []) == PinOutcome(
        kind="unchanged", pinned_url="http://93.184.216.34/api"
    )
    assert build_pinned_url("http:///api", ["93.184.216.34"]) == PinOutcome(
        kind="unchanged", pinned_url="http:///api"
    )


def test_build_pinned_url_rejects_empty_or_blocked_results():
    assert build_pinned_url("http://example.com/api", []) == PinOutcome(kind="rejected")
    assert build_pinned_url("http://example.com/api", ["10.0.0.5"]) == PinOutcome(
        kind="rejected"
    )
    assert build_pinned_url(
        "http://example.com/api", ["93.184.216.34", "192.168.1.1"]
    ) == PinOutcome(kind="rejected")
    # 无法解析的条目跳过，不影响放行
    assert (
        build_pinned_url("http://example.com/api", ["not-an-ip", "93.184.216.34"]).kind
        == "pinned"
    )


# ---------------------------------------------------------------------------
# Phase 3b-part10：DNS 失败归因纯分类段 dns_failure_host
# （只引 ott_sdk.url，不引解释器，不做 DNS 解析）
# ---------------------------------------------------------------------------


def test_dns_failure_host_domain_candidate():
    assert dns_failure_host("http://example.com/api") == "example.com"
    assert dns_failure_host("https://EXAMPLE.com:443/api") == "example.com"
    assert dns_failure_host("http://example.com:80/api") == "example.com"


def test_dns_failure_host_non_candidate_inputs():
    assert dns_failure_host(None) is None
    assert dns_failure_host("") is None
    assert dns_failure_host(123) is None
    assert dns_failure_host("file:///etc/passwd") is None
    assert dns_failure_host("ftp://example.com/data") is None
    assert dns_failure_host("//example.com/api") is None
    assert dns_failure_host("http:///api") is None


def test_dns_failure_host_obfuscated_and_literal_not_candidates():
    # 含 % 或非 ASCII 的 host 是配置非法，不是 DNS 失败
    assert dns_failure_host("http://exa%mple.com/api") is None
    assert dns_failure_host("http://例子.com/api") is None
    # 字面量 IP 被拒是安全策略，不是 DNS 失败
    assert dns_failure_host("http://127.0.0.1/api") is None
    assert dns_failure_host("http://93.184.216.34/api") is None
    assert dns_failure_host("http://[::1]/api") is None
    # 非点分字面量在原实现里 ip_address 判失败，仍进 DNS 段
    assert dns_failure_host("http://2130706433/api") == "2130706433"
