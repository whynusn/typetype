"""ADR-697: 分片综合成绩聚合收口。

综合成绩 = 整篇当一场的单场公式：速度/击键按用时加权、码长按
字数加权、键准沿用单场公式并钳制 0–100；HTML 与纯文本共用
``_aggregate_metrics`` 单点，不再各算一份简单平均。
"""

from __future__ import annotations

from unittest.mock import MagicMock

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.domain.metrics import MetricContext, build_slice_stats
from src.backend.models.entity.session_stat import SessionStat


def _gateway() -> ScoreGateway:
    return ScoreGateway(MagicMock())


def _slice(**overrides) -> dict:
    base = {
        "speed": 60.0,
        "keyStroke": 1.0,
        "codeLength": 1.0,
        "char_count": 100,
        "wrong_char_count": 0,
        "backspace_count": 0,
        "correction_count": 0,
        "time": 100.0,
        "key_stroke_count": 100,
    }
    base.update(overrides)
    return base


def test_unequal_time_speed_and_keystroke_weighted_by_time() -> None:
    """快片 10 秒 + 慢片 100 秒：综合速度是整篇速度，不是两片均值。"""
    slices = [
        _slice(speed=600.0, keyStroke=10.0, time=10.0),
        _slice(speed=60.0, keyStroke=1.0, time=100.0),
    ]
    text = _gateway().build_aggregate_plain_text(slices, 2)
    # (600*10 + 60*100) / 110 = 109.09；简单平均会给出 330.00
    assert "速度109.09" in text
    # (10*10 + 1*100) / 110 = 1.82；简单平均会给出 5.50
    assert "击键1.82" in text


def test_unequal_chars_code_length_weighted_by_chars() -> None:
    """短片高码长不该与长片等权。"""
    slices = [
        _slice(codeLength=4.0, char_count=10, key_stroke_count=40),
        _slice(codeLength=1.0, char_count=1000, key_stroke_count=1000),
    ]
    text = _gateway().build_aggregate_plain_text(slices, 2)
    # (4*10 + 1*1000) / 1010 = 1.03；简单平均会给出 2.50
    assert "码长1.03" in text


def test_key_accuracy_clamped_at_zero() -> None:
    """退格/回改远超键数时键准钳制为 0，不再出现负百分比。"""
    slices = [
        _slice(
            codeLength=4.0,
            char_count=10,
            backspace_count=50,
            correction_count=50,
            key_stroke_count=40,
        )
    ]
    gateway = _gateway()
    assert "键准0.00%" in gateway.build_aggregate_plain_text(slices, 1)
    assert "键准: <b>0.00</b>%" in gateway.build_aggregate_message(slices, 1)


def test_aggregate_equals_whole_session_stat() -> None:
    """不等长两片的综合成绩与把总量塞进一个 SessionStat 逐项一致。"""
    stats = [
        SessionStat(
            time=10.0,
            key_stroke_count=400,
            char_count=100,
            wrong_char_count=3,
            backspace_count=5,
            correction_count=2,
        ),
        SessionStat(
            time=100.0,
            key_stroke_count=100,
            char_count=100,
            wrong_char_count=1,
            backspace_count=1,
            correction_count=10,
        ),
    ]
    slices = [build_slice_stats(MetricContext(stat=s)) for s in stats]
    whole = SessionStat(
        time=110.0,
        key_stroke_count=500,
        char_count=200,
        wrong_char_count=4,
        backspace_count=6,
        correction_count=12,
    )
    text = _gateway().build_aggregate_plain_text(slices, 2)
    assert f"速度{whole.speed:.2f}" in text
    assert f"击键{whole.keyStroke:.2f}" in text
    assert f"码长{whole.codeLength:.2f}" in text
    assert f"键准{whole.keyAccuracy:.2f}%" in text


def test_penalized_speed_counting_carried_by_weighting() -> None:
    """罚分速度按各片计数口径加权，不退回总字数/总用时。"""
    stats = [
        SessionStat(
            time=60.0,
            key_stroke_count=100,
            char_count=100,
            wrong_char_count=10,
            penalized_speed_enabled=True,
        ),
        SessionStat(
            time=60.0,
            key_stroke_count=100,
            char_count=100,
            wrong_char_count=0,
            penalized_speed_enabled=True,
        ),
    ]
    slices = [build_slice_stats(MetricContext(stat=s)) for s in stats]
    text = _gateway().build_aggregate_plain_text(slices, 2)
    # 计数 (50 + 100) 字 / 120 秒 = 75.00；按总字数算是 100.00
    assert "速度75.00" in text


def test_zero_denominators_follow_single_session_definitions() -> None:
    """用时/字数/键数为 0 时与单场定义一致，不除零、不复活旧值。"""
    gateway = _gateway()
    no_time = [_slice(speed=600.0, keyStroke=10.0, time=0.0)]
    text = gateway.build_aggregate_plain_text(no_time, 1)
    assert "速度0.00" in text
    assert "击键0.00" in text

    no_chars = [_slice(codeLength=4.0, char_count=0, key_stroke_count=0)]
    text = gateway.build_aggregate_plain_text(no_chars, 1)
    assert "码长0.00" in text
    assert "键准100.00%" in text


def test_html_and_plain_text_share_aggregate_values() -> None:
    """两份渲染的派生指标逐项相同（共用聚合单点）。"""
    slices = [
        _slice(
            speed=600.0,
            keyStroke=10.0,
            codeLength=4.0,
            time=10.0,
            char_count=10,
            key_stroke_count=40,
            correction_count=1,
        ),
        _slice(speed=60.0, keyStroke=1.0, codeLength=1.0, time=100.0),
    ]
    gateway = _gateway()
    html = gateway.build_aggregate_message(slices, 2)
    text = gateway.build_aggregate_plain_text(slices, 2)
    for label in ("速度", "击键", "码长", "键准"):
        html_value = html.split(f"{label}: <b>")[1].split("</b>")[0]
        plain_value = text.split(label)[1].split(" ")[0].rstrip("%")
        assert html_value == plain_value, label
