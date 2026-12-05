"""ADR-562: runtime_config.py 第三段 Part 3 剩余单点盲区目标测试收口。

目标：``src/backend/config/runtime_config.py`` 97%（911 句 / 25 缺失 /
6 未走完弧）中尾部 update_* 段（1638–1726 行）剩余缺口 →
该段 0 缺失。缺口清单（ADR-561 轮全量覆盖报告）：1638-1639（合法
provider 分支）、1640->1642（base_url 为空弧）、1642->1644（model
为空弧）、1645（合法 api_format 分支）、1647（timeout 分支）、1649
（max_chars 分支）、1681-1684（update_wenlai_user 整段）、1687-1690
（clear_wenlai_user 整段）、1694-1695（update_typing_history_max_records
整段）、1704-1708（update_typing_config 整段）、1717-1726
（update_score_text_config 整段）。fcntl 盲区（10–11 行）留待后续
ADR 按段收口。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
from pathlib import Path

from src.backend.config.runtime_config import RuntimeConfig
from src.backend.models.dto.score_dto import SCORE_TEXT_OPTIONAL_KEYS


def _config(tmp_path: Path) -> tuple[RuntimeConfig, Path]:
    """默认配置 + 把 _config_path 绑定到 tmp 内目标文件。

    RuntimeConfig() 不写盘：目标文件不存在时，任何写盘调用都会留下
    可断言的痕迹；未写盘时目标文件保持不存在。
    """
    config = RuntimeConfig()
    target = tmp_path / "config.json"
    config._config_path = str(target)
    return config, target


def _reload(target: Path) -> RuntimeConfig:
    return RuntimeConfig.load_from_file(str(target))


def _saved_ai(target: Path) -> dict:
    return json.loads(target.read_text(encoding="utf-8"))["ai"]


# ---------------------------------------------------------------------------
# update_ai_config：合法 provider 分支（1638-1639）
# ---------------------------------------------------------------------------


def test_ai_valid_provider_resolves_defaults_when_empty(tmp_path: Path) -> None:
    """合法 provider → 切换 provider 并补齐空的 base_url/model（1638-1639 行）。"""
    config, target = _config(tmp_path)
    config.ai.base_url = ""
    config.ai.model = ""

    config.update_ai_config(provider="qwen")

    assert config.ai.provider == "qwen"
    assert config.ai.base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert config.ai.model == "qwen-turbo"
    assert target.exists()
    reloaded = _reload(target)
    assert reloaded.ai.provider == "qwen"
    assert reloaded.ai.base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert reloaded.ai.model == "qwen-turbo"


def test_ai_valid_provider_keeps_explicit_base_url_and_model(
    tmp_path: Path,
) -> None:
    """合法 provider 不覆盖已显式设置的 base_url/model（1639 行 _resolve_defaults 空值守卫）。"""
    config, target = _config(tmp_path)
    config.ai.base_url = "https://custom.ai"
    config.ai.model = "custom-model"

    config.update_ai_config(provider="openai")

    assert config.ai.provider == "openai"
    assert config.ai.base_url == "https://custom.ai"
    assert config.ai.model == "custom-model"
    assert _saved_ai(target)["provider"] == "openai"
    assert _saved_ai(target)["base_url"] == "https://custom.ai"


def test_ai_invalid_provider_ignored_but_still_saves(tmp_path: Path) -> None:
    """非法 provider → 忽略切换、其余字段不动、仍写盘（1637 行守卫假分支）。"""
    config, target = _config(tmp_path)
    before_url = config.ai.base_url
    before_model = config.ai.model

    config.update_ai_config(provider="bogus")

    assert config.ai.provider == "deepseek"
    assert config.ai.base_url == before_url
    assert config.ai.model == before_model
    assert target.exists()
    assert _reload(target).ai.provider == "deepseek"


# ---------------------------------------------------------------------------
# update_ai_config：base_url / model 为空弧（1640->1642、1642->1644）
# ---------------------------------------------------------------------------


def test_ai_base_url_none_arc_keeps_old_url(tmp_path: Path) -> None:
    """不传 base_url → 旧 base_url 保留、只更新 model（1640->1642 弧）。"""
    config, target = _config(tmp_path)
    before_url = config.ai.base_url

    config.update_ai_config(model="m-only")

    assert config.ai.base_url == before_url
    assert config.ai.model == "m-only"
    assert _saved_ai(target)["model"] == "m-only"
    assert _saved_ai(target)["base_url"] == before_url


def test_ai_model_none_arc_strips_trailing_slash(tmp_path: Path) -> None:
    """不传 model → 旧 model 保留、base_url 去尾斜杠后更新（1642->1644 弧、1641 行）。"""
    config, target = _config(tmp_path)
    before_model = config.ai.model

    config.update_ai_config(base_url="https://x.ai/")

    assert config.ai.base_url == "https://x.ai"
    assert config.ai.model == before_model
    assert _reload(target).ai.base_url == "https://x.ai"
    assert _reload(target).ai.model == before_model


# ---------------------------------------------------------------------------
# update_ai_config：api_format / timeout / max_chars 分支（1645、1647、1649）
# ---------------------------------------------------------------------------


def test_ai_valid_api_format_persisted(tmp_path: Path) -> None:
    """合法 api_format → 切换并写盘（1645 行）。"""
    config, target = _config(tmp_path)

    config.update_ai_config(api_format="anthropic")

    assert config.ai.api_format == "anthropic"
    assert _reload(target).ai.api_format == "anthropic"


def test_ai_invalid_api_format_ignored(tmp_path: Path) -> None:
    """非法 api_format → 忽略切换、保持 openai_chat（1644 行守卫假分支）。"""
    config, target = _config(tmp_path)

    config.update_ai_config(api_format="bogus")

    assert config.ai.api_format == "openai_chat"
    assert _reload(target).ai.api_format == "openai_chat"


def test_ai_timeout_clamped_to_minimum(tmp_path: Path) -> None:
    """timeout 小于 5 → 钳制为 5.0；正常值原样保存（1647 行）。"""
    config, target = _config(tmp_path)

    config.update_ai_config(timeout=2.0)
    assert config.ai.timeout == 5.0
    assert _reload(target).ai.timeout == 5.0

    config.update_ai_config(timeout=60.0)
    assert config.ai.timeout == 60.0
    assert _reload(target).ai.timeout == 60.0


def test_ai_max_chars_clamped_to_minimum(tmp_path: Path) -> None:
    """max_chars 小于 50 → 钳制为 50；正常值原样保存（1649 行）。"""
    config, target = _config(tmp_path)

    config.update_ai_config(max_chars=10)
    assert config.ai.max_chars == 50
    assert _reload(target).ai.max_chars == 50

    config.update_ai_config(max_chars=500)
    assert config.ai.max_chars == 500
    assert _reload(target).ai.max_chars == 500


def test_ai_all_fields_single_call(tmp_path: Path) -> None:
    """六字段齐传 → 全部更新并写盘（1638-1650 行整段）。"""
    config, target = _config(tmp_path)

    config.update_ai_config(
        provider="openai",
        base_url="https://all.ai/",
        model="gpt-x",
        api_format="openai_response",
        timeout=45.0,
        max_chars=1000,
    )

    assert config.ai.provider == "openai"
    assert config.ai.base_url == "https://all.ai"
    assert config.ai.model == "gpt-x"
    assert config.ai.api_format == "openai_response"
    assert config.ai.timeout == 45.0
    assert config.ai.max_chars == 1000
    reloaded = _reload(target)
    assert reloaded.ai.provider == "openai"
    assert reloaded.ai.base_url == "https://all.ai"
    assert reloaded.ai.model == "gpt-x"
    assert reloaded.ai.api_format == "openai_response"
    assert reloaded.ai.timeout == 45.0
    assert reloaded.ai.max_chars == 1000


# ---------------------------------------------------------------------------
# update_wenlai_user：整段（1681-1684）
# ---------------------------------------------------------------------------


def test_wenlai_user_sets_fields_and_persists(tmp_path: Path) -> None:
    """设置晴发文用户三字段并写盘（1681-1684 行）。"""
    config, target = _config(tmp_path)

    config.update_wenlai_user("alice", "Alice", 42)

    assert config.wenlai.username == "alice"
    assert config.wenlai.display_name == "Alice"
    assert config.wenlai.user_id == 42
    assert target.exists()
    reloaded = _reload(target)
    assert reloaded.wenlai.username == "alice"
    assert reloaded.wenlai.display_name == "Alice"
    assert reloaded.wenlai.user_id == 42


def test_wenlai_user_overwrites_previous_user(tmp_path: Path) -> None:
    """再次设置 → 旧用户被整体替换、不残留（1681-1684 行）。"""
    config, target = _config(tmp_path)
    config.update_wenlai_user("alice", "Alice", 42)

    config.update_wenlai_user("bob", "Bob", 7)

    assert config.wenlai.username == "bob"
    assert config.wenlai.display_name == "Bob"
    assert config.wenlai.user_id == 7
    reloaded = _reload(target)
    assert reloaded.wenlai.username == "bob"
    assert reloaded.wenlai.user_id == 7


# ---------------------------------------------------------------------------
# clear_wenlai_user：整段（1687-1690）
# ---------------------------------------------------------------------------


def test_clear_wenlai_user_resets_fields_and_persists(tmp_path: Path) -> None:
    """清除晴发文用户 → 三字段归零并写盘（1687-1690 行）。"""
    config, target = _config(tmp_path)
    config.update_wenlai_user("alice", "Alice", 42)

    config.clear_wenlai_user()

    assert config.wenlai.username == ""
    assert config.wenlai.display_name == ""
    assert config.wenlai.user_id == 0
    reloaded = _reload(target)
    assert reloaded.wenlai.username == ""
    assert reloaded.wenlai.display_name == ""
    assert reloaded.wenlai.user_id == 0


# ---------------------------------------------------------------------------
# update_typing_history_max_records：整段（1694-1695）
# ---------------------------------------------------------------------------


def test_history_max_records_normal_value_persisted(tmp_path: Path) -> None:
    """正常值 → 原样保存并写盘（1694-1695 行）。"""
    config, target = _config(tmp_path)

    config.update_typing_history_max_records(5000)

    assert config.typing_history_max_records == 5000
    assert _reload(target).typing_history_max_records == 5000


def test_history_max_records_clamped_both_ends(tmp_path: Path) -> None:
    """低于下限 100 → 钳制为 100；高于上限 100000 → 钳制为 100000（1694 行）。"""
    config, target = _config(tmp_path)

    config.update_typing_history_max_records(50)
    assert config.typing_history_max_records == 100
    assert _reload(target).typing_history_max_records == 100

    config.update_typing_history_max_records(200000)
    assert config.typing_history_max_records == 100000
    assert _reload(target).typing_history_max_records == 100000


def test_history_max_records_string_input_converted(tmp_path: Path) -> None:
    """字符串输入经 int() 转换后保存（1694 行 int(max_records)）。"""
    config, target = _config(tmp_path)

    config.update_typing_history_max_records("3000")  # type: ignore[arg-type]

    assert config.typing_history_max_records == 3000
    assert _reload(target).typing_history_max_records == 3000


# ---------------------------------------------------------------------------
# update_typing_config：整段（1704-1708）
# ---------------------------------------------------------------------------


def test_typing_config_chord_only(tmp_path: Path) -> None:
    """只开和弦模式 → chord 置真、罚五保持关（1704-1705 行）。"""
    config, target = _config(tmp_path)

    config.update_typing_config(chord_mode_enabled=True)

    assert config.typing.chord_mode_enabled is True
    assert config.typing.penalized_speed_enabled is False
    reloaded = _reload(target)
    assert reloaded.typing.chord_mode_enabled is True
    assert reloaded.typing.penalized_speed_enabled is False


def test_typing_config_penalized_only(tmp_path: Path) -> None:
    """只开罚五 → 罚五置真、和弦保持关（1706-1707 行）。"""
    config, target = _config(tmp_path)

    config.update_typing_config(penalized_speed_enabled=True)

    assert config.typing.chord_mode_enabled is False
    assert config.typing.penalized_speed_enabled is True
    reloaded = _reload(target)
    assert reloaded.typing.chord_mode_enabled is False
    assert reloaded.typing.penalized_speed_enabled is True


def test_typing_config_both_and_falsy_reset(tmp_path: Path) -> None:
    """双开后单关 → 只关指定项；真值经 bool() 强制为 bool（1705、1707 行）。"""
    config, target = _config(tmp_path)
    config.update_typing_config(chord_mode_enabled=True, penalized_speed_enabled=True)

    config.update_typing_config(chord_mode_enabled=False)

    assert config.typing.chord_mode_enabled is False
    assert config.typing.penalized_speed_enabled is True

    config.update_typing_config(chord_mode_enabled=1)  # type: ignore[arg-type]
    assert config.typing.chord_mode_enabled is True
    assert isinstance(config.typing.chord_mode_enabled, bool)
    reloaded = _reload(target)
    assert reloaded.typing.chord_mode_enabled is True
    assert reloaded.typing.penalized_speed_enabled is True


# ---------------------------------------------------------------------------
# update_score_text_config：整段（1717-1726）
# ---------------------------------------------------------------------------


def test_score_text_items_only_keeps_limit(tmp_path: Path) -> None:
    """只传可选项 → 可选项更新、上限保持现值（1717-1720 行）。"""
    config, target = _config(tmp_path)

    config.update_score_text_config(enabled_optional_items=["slow_chars"])

    assert config.score_text.enabled_optional_items == ["slow_chars"]
    assert config.score_text.slow_chars_limit == 10
    reloaded = _reload(target)
    assert reloaded.score_text.enabled_optional_items == ["slow_chars"]
    assert reloaded.score_text.slow_chars_limit == 10


def test_score_text_limit_only_keeps_items(tmp_path: Path) -> None:
    """只传上限 → 上限更新、可选项保持默认全开（1721-1723 行）。"""
    config, target = _config(tmp_path)

    config.update_score_text_config(slow_chars_limit=3)

    assert config.score_text.slow_chars_limit == 3
    assert config.score_text.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)
    reloaded = _reload(target)
    assert reloaded.score_text.slow_chars_limit == 3
    assert reloaded.score_text.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)


def test_score_text_no_args_replaces_with_equal_values_and_saves(
    tmp_path: Path,
) -> None:
    """无参调用 → 等值替换后仍写盘（1717-1726 行整段）。"""
    config, target = _config(tmp_path)
    before_items = list(config.score_text.enabled_optional_items)

    config.update_score_text_config()

    assert config.score_text.enabled_optional_items == before_items
    assert config.score_text.slow_chars_limit == 10
    assert target.exists()
    assert _reload(target).score_text.slow_chars_limit == 10


def test_score_text_invalid_items_cleaned_and_limit_clamped(
    tmp_path: Path,
) -> None:
    """非法/重复可选项由 ScoreTextConfig 清洗、上限钳制到 1–10（1717-1726 行）。"""
    config, target = _config(tmp_path)

    config.update_score_text_config(
        enabled_optional_items=["bogus", "slow_chars", "slow_chars"],
        slow_chars_limit=99,
    )

    assert config.score_text.enabled_optional_items == ["slow_chars"]
    assert config.score_text.slow_chars_limit == 10
    reloaded = _reload(target)
    assert reloaded.score_text.enabled_optional_items == ["slow_chars"]
    assert reloaded.score_text.slow_chars_limit == 10
