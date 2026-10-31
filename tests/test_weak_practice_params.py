"""薄弱字练习生成参数持久化测试（Phase 5-part5，见 ADR-124；种子见 ADR-125）。

- 配置段：config.json 新增 weak_practice 段（char_count /
  repetitions_per_char / line_length / seed），缺失时默认 10 / 5 / 20 / -1，
  越界读回钳制到 QML 面板范围（1–50 / 1–20 / 5–100），非法类型
  回默认值；update_weak_practice_config 写盘、reload 读回、无变化
  不写盘。种子语义：-1 为每次随机，>= 0 为固定种子，负值读回
  归一为 -1。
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
    assert WeakPracticeConfig().seed == -1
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
    # 种子：任何负值归一为 -1（每次随机），非负值原样保留、上限不钳制。
    assert WeakPracticeConfig(seed=-7).seed == -1
    assert WeakPracticeConfig(seed=0).seed == 0
    assert WeakPracticeConfig(seed=123456789).seed == 123456789


def test_from_dict_defaults_when_section_absent():
    config = RuntimeConfig._from_dict({})
    assert config.weak_practice == WeakPracticeConfig()
    assert config.weak_practice.weighted_repetitions is False
    assert config._to_dict()["weak_practice"] == {
        "char_count": 10,
        "repetitions_per_char": 5,
        "line_length": 20,
        "seed": -1,
        "weighted_repetitions": False,
    }


def test_from_dict_round_trip_clamps_and_ignores_bad_types():
    config = RuntimeConfig._from_dict(
        {
            "weak_practice": {
                "char_count": 0,
                "repetitions_per_char": "bad",
                "line_length": 200,
                "seed": -5,
            },
        }
    )
    assert config.weak_practice.char_count == 1
    assert config.weak_practice.repetitions_per_char == 5
    assert config.weak_practice.line_length == 100
    assert config.weak_practice.seed == -1
    rt = config._to_dict()["weak_practice"]
    assert rt == {
        "char_count": 1,
        "repetitions_per_char": 5,
        "line_length": 100,
        "seed": -1,
        "weighted_repetitions": False,
    }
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
    assert saved == {
        "char_count": 20,
        "repetitions_per_char": 3,
        "line_length": 30,
        "seed": -1,
        "weighted_repetitions": False,
    }

    config.reload()
    assert config.weak_practice == WeakPracticeConfig(
        char_count=20, repetitions_per_char=3, line_length=30
    )

    # 部分更新只改传了的字段，其余保持。
    config.update_weak_practice_config(line_length=25)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved == {
        "char_count": 20,
        "repetitions_per_char": 3,
        "line_length": 25,
        "seed": -1,
        "weighted_repetitions": False,
    }


def test_update_weak_practice_seed_persists_and_keeps_when_absent(
    monkeypatch, tmp_path
):
    user_config = tmp_path / "user" / "config.json"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(json.dumps({"text_sources": {}}), encoding="utf-8")
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: user_config,
    )

    config = RuntimeConfig.load_from_file(str(user_config))
    assert config.weak_practice.seed == -1

    # 固定种子写盘、reload 读回；不传种子时保持现种子不变。
    config.update_weak_practice_config(seed=42)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved["seed"] == 42
    config.reload()
    assert config.weak_practice.seed == 42

    config.update_weak_practice_config(line_length=25)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved["seed"] == 42

    # 回到随机：传 -1 写回 -1；传其他负值归一为 -1，不残留负值。
    config.update_weak_practice_config(seed=-1)
    assert (
        json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]["seed"]
        == -1
    )
    config.update_weak_practice_config(seed=7)
    config.update_weak_practice_config(seed=-3)
    assert (
        json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]["seed"]
        == -1
    )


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
    assert '"seed": weak_practice.seed' in bridge
    assert '"seed": -1' in bridge
    assert '"weightedRepetitions": weak_practice.weighted_repetitions' in bridge
    assert '"weightedRepetitions": False' in bridge
    assert "def setWeakPracticeParams(" in bridge
    assert "@Slot(int, int, int, int)" in bridge
    assert "@Slot(int, int, int, int, bool)" in bridge
    assert "runtime_config.update_weak_practice_config(" in bridge
    assert '"char_count": charCount' in bridge
    assert '"repetitions_per_char": repetitionsPerChar' in bridge
    assert '"line_length": lineLength' in bridge
    assert 'kwargs["seed"] = seed' in bridge
    assert 'kwargs["weighted_repetitions"] = weighted_repetitions' in bridge
    assert '@Slot(int, str, "QVariantMap", int, int, int, bool)' in bridge
    assert "weighted_repetitions=bool(weighted_repetitions)" in bridge
    # 种子边界翻译：QML 的 -1（随机）在 Bridge 槽边界归一为后端 None。
    assert (
        "resolved_seed = seed if isinstance(seed, int) and seed >= 0 else None"
        in bridge
    )
    assert "seed=resolved_seed" in bridge


def test_update_weak_practice_weighted_persists_and_keeps_when_absent(
    monkeypatch, tmp_path
):
    # Phase 5-part9：加权开关写盘、reload 读回；不传时保持现值；
    # 非布尔旧值读回时回 False，不抛错。
    user_config = tmp_path / "user" / "config.json"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(json.dumps({"text_sources": {}}), encoding="utf-8")
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: user_config,
    )

    config = RuntimeConfig.load_from_file(str(user_config))
    assert config.weak_practice.weighted_repetitions is False

    config.update_weak_practice_config(weighted_repetitions=True)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved["weighted_repetitions"] is True
    config.reload()
    assert config.weak_practice.weighted_repetitions is True

    config.update_weak_practice_config(line_length=25)
    saved = json.loads(user_config.read_text(encoding="utf-8"))["weak_practice"]
    assert saved["weighted_repetitions"] is True

    config.update_weak_practice_config(weighted_repetitions=False)
    config.reload()
    assert config.weak_practice.weighted_repetitions is False

    bad = RuntimeConfig._from_dict({"weak_practice": {"weighted_repetitions": "yes"}})
    assert bad.weak_practice.weighted_repetitions is False
