"""ADR-563: score_gateway.py 剩余单点盲区目标测试收口。

目标：``src/backend/application/gateways/score_gateway.py`` 17%（98 句 /
75 缺失 / 0 未走完弧）中全部剩余缺口 → 该文件 0 缺失。缺口清单
（ADR-562 轮全量覆盖报告）：44-46（enabled_optional_items 有配置分支）、
50-52（slow_chars_limit 有配置分支）、55（get_score_text_options）、
61（is_score_text_item_enabled）、64-71（set_score_text_item_enabled）、
81-97（update_score_text_config）、101-103（build_score_message 有数据
分支）、110-112（build_score_plain_text 有数据分支）、119-122
（copy_score_to_clipboard）、131-175（build_aggregate_message）、
181-202（build_aggregate_plain_text）。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

from pathlib import Path

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.config.runtime_config import RuntimeConfig, ScoreTextConfig
from src.backend.models.dto.score_dto import (
    SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS,
    SCORE_TEXT_OPTIONAL_KEYS,
)
from src.backend.models.entity.session_stat import SessionStat


class _FakeRuntimeConfig:
    """只记录 update_score_text_config 调用的假配置（用于断言委托是否发生）。"""

    def __init__(self) -> None:
        self.score_text = ScoreTextConfig()
        self.update_calls: list[dict] = []

    def update_score_text_config(self, **kwargs) -> None:
        self.update_calls.append(kwargs)


class _FakeClipboard:
    """记录 setText 调用的假剪贴板。"""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def setText(self, text: str, mode=None) -> None:  # noqa: N802 - 协议方法名
        self.texts.append(text)


def _config(tmp_path: Path) -> tuple[RuntimeConfig, Path]:
    """默认配置 + 把 _config_path 绑定到 tmp 内目标文件（ADR-562 同款）。"""
    config = RuntimeConfig()
    target = tmp_path / "config.json"
    config._config_path = str(target)
    return config, target


def _stat() -> SessionStat:
    """速度 240.00 / 击键 5.00 / 码长 1.25 / 键准 97.50 的一场成绩。"""
    return SessionStat(
        time=60.0,
        key_stroke_count=300,
        char_count=240,
        wrong_char_count=10,
        backspace_count=5,
        correction_count=2,
        peak_speed=300.0,
        peak_key_stroke=6.0,
        peak_code_length=1.5,
        slow_chars=[("的", 1.5), ("是", 2.0)],
        date="2024-01-01 00:00:00",
    )


def _slice(
    speed: float,
    key_stroke: float,
    code_length: float,
    char_count: int,
    wrong: int,
    backspace: int,
    correction: int,
    time: float,
    key_strokes: int | None = 300,
) -> dict:
    """一片 SessionStat 快照（dict 格式）；key_strokes 为 None 时缺该键。"""
    item = {
        "speed": speed,
        "keyStroke": key_stroke,
        "codeLength": code_length,
        "char_count": char_count,
        "wrong_char_count": wrong,
        "backspace_count": backspace,
        "correction_count": correction,
        "time": time,
    }
    if key_strokes is not None:
        item["key_stroke_count"] = key_strokes
    return item


# ---------------------------------------------------------------------------
# 属性与可选项：默认与有配置两路（44-46、50-52、55、61）
# ---------------------------------------------------------------------------


def test_defaults_all_optional_items_on_limit_10() -> None:
    """无配置时默认可选项全开、上限 10（42-52 行的无配置分支）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)
    assert gateway.slow_chars_limit == 10


def test_properties_read_from_runtime_config(tmp_path: Path) -> None:
    """有配置时属性读配置（44-46、50-52 行的有配置分支）。"""
    config, _target = _config(tmp_path)
    config.update_score_text_config(
        enabled_optional_items=["wrong_chars"], slow_chars_limit=3
    )
    gateway = ScoreGateway(_FakeClipboard(), runtime_config=config)

    assert gateway.enabled_optional_items == ["wrong_chars"]
    assert gateway.slow_chars_limit == 3


def test_get_score_text_options_matches_definitions() -> None:
    """可选项列表与 SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS 一一对应（55 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.get_score_text_options() == [
        {"key": key, "label": label}
        for key, label in SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS
    ]


def test_is_score_text_item_enabled() -> None:
    """默认键开启、未知键关闭；关掉后即关闭（61 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.is_score_text_item_enabled("wrong_chars") is True
    assert gateway.is_score_text_item_enabled("bogus") is False

    gateway.set_score_text_item_enabled("wrong_chars", False)
    assert gateway.is_score_text_item_enabled("wrong_chars") is False


# ---------------------------------------------------------------------------
# set_score_text_item_enabled：无配置本地路径（64-71）
# ---------------------------------------------------------------------------


def test_set_invalid_key_is_noop() -> None:
    """非法键开/关均不改变可选项列表（64-65 行守卫）。"""
    gateway = ScoreGateway(_FakeClipboard())
    before = gateway.enabled_optional_items

    gateway.set_score_text_item_enabled("bogus", False)
    gateway.set_score_text_item_enabled("bogus", True)

    assert gateway.enabled_optional_items == before


def test_set_invalid_key_does_not_delegate_to_config() -> None:
    """非法键不委托给配置：update_score_text_config 一次也不调（64-65 行守卫）。

    真实配置下非法键经规范键过滤后状态不变，守卫本身只能由此观测。
    """
    config = _FakeRuntimeConfig()
    gateway = ScoreGateway(_FakeClipboard(), runtime_config=config)

    gateway.set_score_text_item_enabled("bogus", False)
    gateway.set_score_text_item_enabled("bogus", True)

    assert config.update_calls == []


def test_set_disable_then_enable_restores_canonical_order() -> None:
    """关掉再打开：回到规范顺序位置，不重复（66-71 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    gateway.set_score_text_item_enabled("wrong_chars", False)
    assert "wrong_chars" not in gateway.enabled_optional_items
    assert gateway.enabled_optional_items == [
        k for k in SCORE_TEXT_OPTIONAL_KEYS if k != "wrong_chars"
    ]

    gateway.set_score_text_item_enabled("wrong_chars", True)
    assert gateway.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)


def test_set_enable_already_enabled_no_duplicate() -> None:
    """已开启的键再开一次不重复（66-71 行的 add 路径）。"""
    gateway = ScoreGateway(_FakeClipboard())

    gateway.set_score_text_item_enabled("wrong_chars", True)

    assert gateway.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)


def test_set_with_config_delegates_and_persists(tmp_path: Path) -> None:
    """有配置时经 update_score_text_config 委托并写盘（63-71、75-83 行）。"""
    config, target = _config(tmp_path)
    gateway = ScoreGateway(_FakeClipboard(), runtime_config=config)

    gateway.set_score_text_item_enabled("backspaces", False)

    assert "backspaces" not in config.score_text.enabled_optional_items
    assert "backspaces" not in gateway.enabled_optional_items
    assert target.exists()
    assert (
        "backspaces"
        not in RuntimeConfig.load_from_file(
            str(target)
        ).score_text.enabled_optional_items
    )


# ---------------------------------------------------------------------------
# update_score_text_config：无配置本地路径（81-97）
# ---------------------------------------------------------------------------


def test_update_cleans_items_preserving_input_order() -> None:
    """本地清洗：去非法、去重、保留输入顺序（88-95 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    gateway.update_score_text_config(
        enabled_optional_items=["slow_chars", "bogus", "slow_chars", "wrong_chars"]
    )

    assert gateway.enabled_optional_items == ["slow_chars", "wrong_chars"]


def test_update_slow_chars_limit_clamps() -> None:
    """本地上限：0→1、99→10、字符串经 int() 转换（96-97 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    gateway.update_score_text_config(slow_chars_limit=0)
    assert gateway.slow_chars_limit == 1

    gateway.update_score_text_config(slow_chars_limit=99)
    assert gateway.slow_chars_limit == 10

    # ADR-719：字符串数字不再冒充整数，整包拒绝保持现值 10。
    gateway.update_score_text_config(slow_chars_limit="5")
    assert gateway.slow_chars_limit == 10


def test_update_no_args_is_noop() -> None:
    """无参调用：可选项与上限均不变（84、96 行的 None 守卫）。"""
    gateway = ScoreGateway(_FakeClipboard())

    gateway.update_score_text_config()

    assert gateway.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)
    assert gateway.slow_chars_limit == 10


def test_update_with_config_delegates(tmp_path: Path) -> None:
    """有配置时委托给 RuntimeConfig 并写盘（75-83 行）。"""
    config, target = _config(tmp_path)
    gateway = ScoreGateway(_FakeClipboard(), runtime_config=config)

    gateway.update_score_text_config(
        enabled_optional_items=["time"], slow_chars_limit=2
    )

    assert config.score_text.enabled_optional_items == ["time"]
    assert config.score_text.slow_chars_limit == 2
    assert target.exists()
    reloaded = RuntimeConfig.load_from_file(str(target))
    assert reloaded.score_text.enabled_optional_items == ["time"]
    assert reloaded.score_text.slow_chars_limit == 2


# ---------------------------------------------------------------------------
# build_score_message / build_score_plain_text（99-115）
# ---------------------------------------------------------------------------


def test_build_score_message_none() -> None:
    """无成绩数据 → “获取分数失败”（101 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.build_score_message(None) == "获取分数失败"


def test_build_score_message_with_data() -> None:
    """有数据 → HTML 含速度/错字/峰值/慢字（102-103 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    html = gateway.build_score_message(_stat())

    assert "速度: <b>240.00</b> 字/分<br>" in html
    assert "错字: <b>10</b> 字<br>" in html
    assert "峰值: <b>300.00/6.00/1.50</b><br>" in html
    assert "慢字: 是(2.0s), 的(1.5s)<br>" in html


def test_build_score_message_disabled_item_hidden() -> None:
    """关掉的可选项不在 HTML 里（102-103 行的 enabled 门控）。"""
    gateway = ScoreGateway(_FakeClipboard())
    gateway.set_score_text_item_enabled("wrong_chars", False)
    gateway.set_score_text_item_enabled("peak", False)
    gateway.set_score_text_item_enabled("slow_chars", False)

    html = gateway.build_score_message(_stat())

    assert "错字" not in html
    assert "峰值" not in html
    assert "慢字" not in html
    assert "速度: <b>240.00</b> 字/分<br>" in html


def test_build_score_plain_text_none() -> None:
    """无成绩数据 → 空串（110 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.build_score_plain_text(None) == ""


def test_build_score_plain_text_with_data() -> None:
    """有数据 → 木易单行纯文本（111-112 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    text = gateway.build_score_plain_text(_stat())

    assert "速度240.00" in text
    assert "错字10" in text
    assert "峰值300.00/6.00/1.50" in text
    assert "慢字:是(2.0s),的(1.5s)" in text


def test_build_score_plain_text_slow_chars_limit() -> None:
    """慢字按上限截断，只留最慢的一条（111-112 行的 limit 门控）。"""
    gateway = ScoreGateway(_FakeClipboard())
    gateway.update_score_text_config(slow_chars_limit=1)

    text = gateway.build_score_plain_text(_stat())

    assert "慢字:是(2.0s)" in text
    assert "的(1.5s)" not in text


# ---------------------------------------------------------------------------
# copy_score_to_clipboard（117-122）
# ---------------------------------------------------------------------------


def test_copy_none_does_not_touch_clipboard() -> None:
    """无数据 → 剪贴板不动（119-120 行的空文本守卫）。"""
    clipboard = _FakeClipboard()
    gateway = ScoreGateway(clipboard)

    gateway.copy_score_to_clipboard(None)

    assert clipboard.texts == []


def test_copy_with_data_writes_plain_text() -> None:
    """有数据 → 恰写一次纯文本，与 build_score_plain_text 一致（121-122 行）。"""
    clipboard = _FakeClipboard()
    gateway = ScoreGateway(clipboard)
    stat = _stat()

    gateway.copy_score_to_clipboard(stat)

    assert clipboard.texts == [gateway.build_score_plain_text(stat)]


# ---------------------------------------------------------------------------
# build_aggregate_message（124-175）
# ---------------------------------------------------------------------------


def test_aggregate_message_empty() -> None:
    """空片列表 → 空串（131 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.build_aggregate_message([], 0) == ""


def test_aggregate_message_two_slices_exact() -> None:
    """两片聚合：均值/合计/键准全量精确匹配（132-175 行）。"""
    gateway = ScoreGateway(_FakeClipboard())
    slices = [
        _slice(100, 5, 1.0, 100, 5, 3, 1, 60, 300),
        _slice(200, 6.5, 1.5, 200, 10, 6, 3, 120, 600),
    ]

    assert gateway.build_aggregate_message(slices, 2) == (
        "<b>综合成绩（2片）</b><br>"
        "速度: <b>166.67</b> 字/分<br>"
        "击键: <b>6.00</b> 击/秒<br>"
        "码长: <b>1.33</b> 击/字<br>"
        "错字: <b>15</b> 字<br>"
        "回改: <b>4</b> 次<br>"
        "退格: <b>9</b> 次<br>"
        "键准: <b>98.41</b>%<br>"
        "字数: <b>300</b><br>"
        "用时: <b>180.000</b>秒<br>"
        "键数: <b>900</b><br>"
    )


def test_aggregate_message_zero_keystrokes_accuracy_100() -> None:
    """键数为 0（缺 key_stroke_count 键）→ 键准 100.00（145-150 行 else 分支）。"""
    gateway = ScoreGateway(_FakeClipboard())
    slices = [_slice(100, 5, 1.0, 100, 5, 3, 1, 60, None)]

    html = gateway.build_aggregate_message(slices, 1)

    assert "键准: <b>100.00</b>%<br>" in html
    assert "键数: <b>0</b><br>" in html


def test_aggregate_message_header_uses_slice_count_arg() -> None:
    """标题用 slice_count 参数，均值仍按实际片数算（124-137、160 行）。"""
    gateway = ScoreGateway(_FakeClipboard())
    slices = [_slice(100, 5, 1.0, 100, 5, 3, 1, 60, 300)]

    html = gateway.build_aggregate_message(slices, 3)

    assert html.startswith("<b>综合成绩（3片）</b><br>")
    assert "速度: <b>100.00</b> 字/分<br>" in html


# ---------------------------------------------------------------------------
# build_aggregate_plain_text（177-202）
# ---------------------------------------------------------------------------


def test_aggregate_plain_text_empty() -> None:
    """空片列表 → 空串（184 行）。"""
    gateway = ScoreGateway(_FakeClipboard())

    assert gateway.build_aggregate_plain_text([], 0) == ""


def test_aggregate_plain_text_two_slices_exact() -> None:
    """两片聚合纯文本全量精确匹配（185-202 行）。"""
    gateway = ScoreGateway(_FakeClipboard())
    slices = [
        _slice(100, 5, 1.0, 100, 5, 3, 1, 60, 300),
        _slice(200, 6.5, 1.5, 200, 10, 6, 3, 120, 600),
    ]

    assert gateway.build_aggregate_plain_text(slices, 2) == (
        "综合成绩（2片） 速度166.67 击键6.00 码长1.33 字数300 错字15 "
        "用时180.000秒 键准98.41% 回改4 键数900 退格9"
    )


def test_aggregate_plain_text_zero_keystrokes() -> None:
    """键数为 0 → 键准 100.00%（193-198 行 else 分支）。"""
    gateway = ScoreGateway(_FakeClipboard())
    slices = [_slice(100, 5, 1.0, 100, 5, 3, 1, 60, None)]

    assert "键准100.00%" in gateway.build_aggregate_plain_text(slices, 1)
