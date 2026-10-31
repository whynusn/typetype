"""薄弱字练习生成参数持久化测试（Phase 5-part5，见 ADR-124）。

- 配置段：config.json 新增 weak_practice 段（char_count /
  repetitions_per_char / line_length），缺失时默认 10 / 5 / 20，
  越界读回钳制到 QML 面板范围（1–50 / 1–20 / 5–100），非法类型
  回默认值；update_weak_practice_config 写盘、reload 读回、无变化
  不写盘。
- 接线（静态，与 test_qml_weak_practice_generator.py 同款手法）：
  Bridge 的 getWeakPracticeParams / setWeakPracticeParams 槽与
  QML 生成器的读回 / 写回函数一一对应，页面仍不持有参数属性。
"""

import json
from pathlib import Path

from src.backend.config.runtime_config import RuntimeConfig, WeakPracticeConfig


def test_weak_practice_config_defaults_and_clamps():
    assert WeakPracticeConfig().char_count == 10
    assert WeakPracticeConfig().repetitions_per_char == 5
    assert WeakPracticeConfig().line_length == 20
    clamped = WeakPracticeConfig(char_count=0, repetitions_per_char=99, line_length=3)
    assert clamped.char_count == 1
    assert clamped.repetitions_per_char == 20
    assert clamped.line_length == 5
    clamped = WeakPracticeConfig(
        char_count=999, repetitions_per_char=0, line_length=999
    )
    assert clamped.char_count == 50
    assert clamped.repetitions_per_char == 1
    assert clamped.line_length == 100


def test_from_dict_defaults_when_section_absent():
    config = RuntimeConfig._from_dict({})
    assert config.weak_practice == WeakPracticeConfig()
    assert config._to_dict()["weak_practice"] == {
        "char_count": 10,
        "repetitions_per_char": 5,
        "line_length": 20,
    }


def test_from_dict_round_trip_clamps_and_ignores_bad_types():
    config = RuntimeConfig._from_dict(
        {
            "weak_practice": {
                "char_count": 0,
                "repetitions_per_char": "bad",
                "line_length": 200,
            },
        }
    )
    assert config.weak_practice.char_count == 1
    assert config.weak_practice.repetitions_per_char == 5
    assert config.weak_practice.line_length == 100
    rt = config._to_dict()["weak_practice"]
    assert rt == {"char_count": 1, "repetitions_per_char": 5, "line_length": 100}
    assert RuntimeConfig._from_dict({"weak_practice": rt}).weak_practice == (
        config.weak_practice
    )


def test_update_weak_practice_config_persists_and_reloads(monkeypatch, tmp_path):
    user_config = tmp_path / "user" / "config.json"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(json.dumps({"text_sources": {}}), encoding="utf-8")
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: user_config,
    )

    config = RuntimeConfig.load_from_file(str(user_config))
    config.update_weak_practice_config(
        char_count=20, repetitions_per_char=3, line_length=30
    )

    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved == {"char_count": 20, "repetitions_per_char": 3, "line_length": 30}

    config.reload()
    assert config.weak_practice == WeakPracticeConfig(
        char_count=20, repetitions_per_char=3, line_length=30
    )

    # 部分更新只改传了的字段，其余保持。
    config.update_weak_practice_config(line_length=25)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved == {"char_count": 20, "repetitions_per_char": 3, "line_length": 25}


def test_update_weak_practice_config_no_write_when_unchanged(monkeypatch, tmp_path):
    user_config = tmp_path / "user" / "config.json"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(
        json.dumps(
            {
                "text_sources": {},
                "weak_practice": {
                    "char_count": 20,
                    "repetitions_per_char": 3,
                    "line_length": 30,
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: user_config,
    )

    config = RuntimeConfig.load_from_file(str(user_config))
    before = user_config.read_text(encoding="utf-8")
    config.update_weak_practice_config(
        char_count=20, repetitions_per_char=3, line_length=30
    )
    assert user_config.read_text(encoding="utf-8") == before


def test_bridge_params_slots_wire_to_runtime_config():
    repo_root = Path(__file__).resolve().parents[1]
    bridge = (repo_root / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert '@Slot(result="QVariantMap")' in bridge
    assert "def getWeakPracticeParams(self) -> dict:" in bridge
    assert '"charCount": weak_practice.char_count' in bridge
    assert '"repetitionsPerChar": weak_practice.repetitions_per_char' in bridge
    assert '"lineLength": weak_practice.line_length' in bridge
    assert "def setWeakPracticeParams(" in bridge
    assert "runtime_config.update_weak_practice_config(" in bridge
    assert "char_count=charCount" in bridge
    assert "repetitions_per_char=repetitionsPerChar" in bridge
    assert "line_length=lineLength" in bridge
