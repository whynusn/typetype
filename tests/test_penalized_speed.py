"""错一罚五（ADR-147，fork b2caded 重实现，默认关 + 设置开关）。

速度单点在 SessionStat.speed：开启后改用有效字数
max(0, char_count - wrong_char_count * 5)，覆盖实时、峰值、历史、
成绩文本（均读 .speed）；关闭时口径与旧版一致。
"""

from pathlib import Path

from src.backend.config.runtime_config import RuntimeConfig, TypingConfig
from src.backend.domain.services.typing_service import TypingService
from src.backend.models.entity.session_stat import SessionStat

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _service_with_penalized(enabled: bool) -> TypingService:
    return TypingService(penalized_speed_provider=lambda: enabled)


def test_penalized_char_count_clamps_at_zero():
    assert SessionStat(char_count=240, wrong_char_count=0).penalized_char_count == 240
    assert SessionStat(char_count=240, wrong_char_count=10).penalized_char_count == 190
    assert SessionStat(char_count=10, wrong_char_count=5).penalized_char_count == 0


def test_speed_off_by_default_matches_old_formula():
    stat = SessionStat(time=60.0, char_count=240, wrong_char_count=10)
    assert stat.penalized_speed_enabled is False
    assert stat.speed == 240.0


def test_speed_uses_penalized_count_when_enabled():
    stat = SessionStat(
        time=60.0,
        char_count=240,
        wrong_char_count=10,
        penalized_speed_enabled=True,
    )
    assert stat.speed == 190.0


def test_service_syncs_flag_and_replay_stays_equivalent():
    service = _service_with_penalized(True)
    service.set_total_chars(240)
    service.start()
    # 经一次事件后标志已同步，速度按罚五算
    assert service.score_data.penalized_speed_enabled is True
    assert service.verify_replay() is True


def test_typing_config_round_trip_defaults_off():
    cfg = TypingConfig()
    assert cfg.penalized_speed_enabled is False
    loaded = RuntimeConfig._from_dict({"typing": {"penalized_speed_enabled": True}})
    assert loaded.typing.penalized_speed_enabled is True
    assert loaded._to_dict()["typing"]["penalized_speed_enabled"] is True


def test_bridge_and_qml_expose_penalized_switch():
    bridge = (PROJECT_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert "penalizedSpeedChanged" in bridge
    assert "penalizedSpeedEnabled" in bridge
    assert "setPenalizedSpeedEnabled" in bridge
    qml = (PROJECT_ROOT / "src/qml/settings/TypingSection.qml").read_text(
        encoding="utf-8"
    )
    assert "penalizedSpeedEnabled" in qml
    assert "setPenalizedSpeedEnabled" in qml
