"""ADR-542: ott_sdk 四处 90%+ 叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-541 轮，
hidden_files/coverage_adr541_src.txt）。四处均为 90%+ 近失模块，
各剩 1-4 处行缺失：

- dsl_value.py 98%：value_bytes 里 json.dumps 抛错的 return 0（54-55 行）。
- script_download.py 97%：validate_script_url 里 urlparse 抛错的
  return False（56-57 行）。
- pinning.py 93%：_raw_parts 非字符串/空串的 return None（68 行）、
  urlparse 抛错的 return None（71-72 行）、pinned_manifest_url 里
  第二次 urlparse 抛错的 return None（106-107 行，见“已知局限”）。
- url.py 92%：classify_url 里 urlparse 抛错（81-82 行）与 host 为空
  （96 行）、prepare_pin 里 urlparse 抛错（220-221 行）、
  build_pinned_url 里非字符串/空白（251 行）、urlparse 抛错
  （254-255 行）、port 越界（271-272 行）、dns_failure_host 里
  urlparse 抛错（323-324 行）。

生产代码一字未动，只加测试锁定上述防卫/回退语义。
"""

from src.backend.ott_sdk.dsl_value import value_bytes
from src.backend.ott_sdk.pinning import extract_repo_ref, pinned_manifest_url
from src.backend.ott_sdk.script_download import validate_script_url
from src.backend.ott_sdk.url import (
    PinOutcome,
    PinPlan,
    build_pinned_url,
    classify_url,
    dns_failure_host,
    prepare_pin,
)


# ---------------------------------------------------------------------------
# dsl_value.value_bytes：json.dumps 序列化失败计 0（54-55 行）
# ---------------------------------------------------------------------------


def test_value_bytes_unserializable_list_returns_zero():
    assert value_bytes([object()]) == 0


def test_value_bytes_circular_list_returns_zero():
    circular: list = []
    circular.append(circular)
    assert value_bytes(circular) == 0


# ---------------------------------------------------------------------------
# script_download.validate_script_url：urlparse 抛错即拒绝（56-57 行）
# ---------------------------------------------------------------------------


def test_validate_script_url_invalid_ipv6_rejected():
    assert validate_script_url("http://[::1") is False


# ---------------------------------------------------------------------------
# pinning._raw_parts / pinned_manifest_url：非 raw 形态的 None/空串口径
# ---------------------------------------------------------------------------


def test_extract_repo_ref_empty_and_non_string_is_empty():
    assert extract_repo_ref("") == ""
    assert extract_repo_ref(None) == ""  # type: ignore[arg-type]


def test_extract_repo_ref_invalid_ipv6_is_empty():
    assert extract_repo_ref("http://[::1") == ""


def test_pinned_manifest_url_empty_url_is_none():
    assert pinned_manifest_url("", "v1.0.0") is None


# ---------------------------------------------------------------------------
# url.classify_url / prepare_pin / build_pinned_url / dns_failure_host：
# 解析抛错与 host/端口防卫分支
# ---------------------------------------------------------------------------


def test_classify_url_invalid_ipv6_rejected():
    assert classify_url("http://[::1").kind == "rejected"


def test_classify_url_missing_hostname_rejected():
    assert classify_url("http:///path").kind == "rejected"


def test_prepare_pin_invalid_ipv6_rejected():
    assert prepare_pin("http://[::1") == PinPlan(kind="rejected")


def test_build_pinned_url_non_string_and_blank_rejected():
    assert build_pinned_url(None, ["93.184.216.34"]) == PinOutcome(kind="rejected")
    assert build_pinned_url("", ["93.184.216.34"]) == PinOutcome(kind="rejected")


def test_build_pinned_url_invalid_ipv6_rejected():
    assert build_pinned_url("http://[::1", ["93.184.216.34"]) == PinOutcome(
        kind="rejected"
    )


def test_build_pinned_url_out_of_range_port_rejected():
    assert build_pinned_url(
        "http://example.com:99999/", ["93.184.216.34"]
    ) == PinOutcome(kind="rejected")


def test_dns_failure_host_invalid_ipv6_is_none():
    assert dns_failure_host("http://[::1") is None
