"""OTT SDK 规则请求 URL 纯语法校验测试（Phase 3b-part7）。

本测试只引 ott_sdk.url（不引解释器，不做网络/DNS）：
classify_url 的 scheme、端口、host 形态、localhost 与字面量
IP 拦截口径必须与原 integration/ott_rule_interpreter.py 的
validate_url 纯语法段逐项一致；域名分支的 DNS 解析与解析
结果校验不在此列，由解释器目标测试覆盖。
"""

from src.backend.ott_sdk.url import UrlSyntax, classify_url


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
