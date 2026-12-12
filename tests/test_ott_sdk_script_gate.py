"""OTT SDK ott-script API level 门控纯核心测试（Phase 3b-part19）。

只引 ott_sdk.script_gate，不引 integration、不做网络：覆盖
无门槛放行、门槛等于/低于客户端放行、高于客户端跳过、
非法值跳过，以及 int() 截断等原实现边缘口径（勿“修正”）。
"""

from src.backend.ott_sdk.script_gate import classify_script_api_level

CLIENT = 2


def test_none_means_no_gate():
    assert classify_script_api_level(None, CLIENT) is None


def test_at_or_below_client_level_passes():
    assert classify_script_api_level(1, CLIENT) is None
    assert classify_script_api_level(2, CLIENT) is None
    assert classify_script_api_level("2", CLIENT) == "invalid"  # ADR-724 数字串不冒充


def test_above_client_level_is_too_high():
    assert classify_script_api_level(3, CLIENT) == "too_high"
    assert classify_script_api_level("3", CLIENT) == "invalid"


def test_unconvertible_value_is_invalid():
    assert classify_script_api_level("abc", CLIENT) == "invalid"
    assert classify_script_api_level([], CLIENT) == "invalid"
    assert classify_script_api_level({}, CLIENT) == "invalid"


def test_int_truncation_is_preserved_not_fixed():
    # 原实现用 int()：2.9 截断为 2，放行；3.9 截断为 3，跳过。
    assert classify_script_api_level(2.9, CLIENT) == "invalid"  # ADR-724 浮点不截断
    assert classify_script_api_level(3.9, CLIENT) == "invalid"
