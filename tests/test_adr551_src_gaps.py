"""ADR-551：两处近失模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-550 轮，hidden_files/coverage_adr550_src.txt）：
- application/session_context.py 85%（317 句 / 34 缺失 / 18 未走完弧）：
  setup_custom / clipboard / shuffle 三个 setup（109-111、114-116、
  119-121 行）、setup_slice_mode 空文本 / 非正片长早退（205 行）、
  get_current_slice_text 越界回空（246 行）、get_shuffled_slice_text
  空内容（264 行）、collect_slice_result 空入参（281 行）与片索引
  越界（285 行）、check_slice_result 无成绩（328 行）与当前片为
  None（332 行）、降击属性三 getter（352、356、360 行）、
  decrease_metrics_on_fail 三守卫假弧（365->369、369->371、
  371->373）、save / restore 越界静默（413->exit、419->exit）、
  get_slice_metrics 整方法（424-427 行）、get_slice_status 非分片
  回空（436 行）与推进后回退分支（454-460 行）、get_aggregate_data
  无成绩回 None（476 行）、get_slice_pass_count 越界回 0（492 行）、
  reset_slice_pass_count 越界静默（554->exit）、back_slice 整方法
  （566-568 行）。setup_slice_mode 的 _slice_total <= 0 早退（212 行）
  已证严格不可达（见 ADR-551），不写测试。
- presentation/models/open_library_model.py 85%（225 句 / 27 缺失 /
  20 未走完弧）：data() 非法索引（136 行）与未知 role（139 行）、
  12 个 role 分支（143、145、147、152、154、156、158、160、162、
  164、166、170 行）、setEntries 槽（202 行）、setSourceFilter /
  setSearch 相同值早退（208、216 行）、setSearch 活跃态不变不发信号
  （220->222 弧）、isExpanded 槽（243 行）、toggleGroup 搜索态取消
  收起（249 行）与保存失败吞错（259-260 行）、toggleHistory 取消
  展开（266 行）、四个只读属性 getter（283、288、293、298 行）。
  data() 末尾 return None（179 行）已证严格不可达（见 ADR-551），
  不写测试。
- 附带收口：domain/services/char_stats_service.py 1076->1072 弧——
  ADR-550 轮全量表曾走完，本轮全量表抖掉（_session_dirty 是 set，
  迭代顺序随进程哈希种子变化）；补一则顺序受控的确定性测试锁定，
  不写生产代码。

生产代码一字未动，QML 一字未动。
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QModelIndex

from src.backend.application.session_context import (
    SessionPhase,
    SourceMode,
    TypingSessionContext,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat
from src.backend.presentation.models.open_library_model import OpenLibraryListModel


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


# ------------------------------------------------------------------
# session_context：setup 三族 + setup_slice_mode 守卫
# ------------------------------------------------------------------


def test_setup_custom_session():
    ctx = TypingSessionContext()
    ctx.setup_custom_session(source_key="custom")
    assert ctx.source_mode == SourceMode.CUSTOM
    assert ctx.text_id is None
    assert ctx.phase == SessionPhase.READY


def test_setup_clipboard_session():
    ctx = TypingSessionContext()
    ctx.setup_clipboard_session()
    assert ctx.source_mode == SourceMode.CLIPBOARD
    assert ctx.text_id is None
    assert ctx.phase == SessionPhase.READY


def test_setup_shuffle_session():
    ctx = TypingSessionContext()
    ctx.setup_shuffle_session()
    assert ctx.source_mode == SourceMode.SHUFFLE
    assert ctx.text_id is None
    assert ctx.phase == SessionPhase.READY


@pytest.mark.parametrize(
    ("text", "size"),
    [("", 1), ("abc", 0), ("abc", -2)],
)
def test_setup_slice_mode_invalid_input_returns_zero(text, size):
    ctx = TypingSessionContext()
    assert ctx.setup_slice_mode(text, size, 1, 0, 0, 0, 1, "retype") == 0
    assert ctx.phase == SessionPhase.IDLE
    assert ctx.source_mode is None
    assert ctx.slice_total == 0


# ------------------------------------------------------------------
# session_context：取片 / 乱序 / 收集
# ------------------------------------------------------------------


def test_get_current_slice_text_beyond_end_returns_empty():
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abcd", 2, 1, 0, 0, 0, 1, "retype")
    assert ctx.slice_total == 2
    ctx.set_slice_index(3)  # start == len(text)
    assert ctx.get_current_slice_text() == ""
    ctx.set_slice_index(5)  # start > len(text)
    assert ctx.get_current_slice_text() == ""


def test_get_shuffled_slice_text_empty_returns_empty():
    ctx = TypingSessionContext()
    assert ctx.get_shuffled_slice_text() == ""


def test_get_shuffled_slice_text_is_permutation():
    ctx = TypingSessionContext()
    ctx.current_slice_content = "abcd"
    out = ctx.get_shuffled_slice_text()
    assert sorted(out) == ["a", "b", "c", "d"]
    assert len(out) == 4


def test_collect_slice_result_none_is_noop():
    ctx = TypingSessionContext()
    ctx.collect_slice_result(None)
    assert ctx._slice_stats == []
    assert ctx.get_aggregate_data() is None


def test_collect_slice_result_before_first_slice_is_noop():
    ctx = TypingSessionContext()
    ctx.collect_slice_result(
        {"speed": 80, "keyAccuracy": 95, "keyStroke": 5, "wrong_char_count": 0}
    )
    assert ctx._slice_stats == []
    assert ctx.get_aggregate_data() is None


# ------------------------------------------------------------------
# session_context：check_slice_result 两路 fail
# ------------------------------------------------------------------


def test_check_slice_result_fail_without_stats():
    ctx = TypingSessionContext()
    assert ctx.check_slice_result() == "fail"
    assert ctx.should_retype() is True


def test_check_slice_result_fail_when_current_is_none():
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abc", 1, 1, 0, 0, 0, 1, "retype")
    ctx.set_slice_index(2)
    ctx.collect_slice_result(
        {"speed": 120, "keyAccuracy": 95, "keyStroke": 5, "wrong_char_count": 0}
    )
    assert ctx._slice_stats[0] is None  # 第 1 片留空位
    ctx.set_slice_index(1)
    assert ctx.check_slice_result() == "fail"


# ------------------------------------------------------------------
# session_context：降击属性 + decrease_metrics_on_fail
# ------------------------------------------------------------------


def test_decrease_properties_defaults_and_after_setup():
    ctx = TypingSessionContext()
    assert ctx.key_stroke_decrease == 0.0
    assert ctx.speed_decrease == 0
    assert ctx.accuracy_decrease == 0
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        6.0,
        100,
        95,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=0.5,
        speed_decrease=5,
        accuracy_decrease=1,
    )
    assert ctx.key_stroke_decrease == 0.5
    assert ctx.speed_decrease == 5
    assert ctx.accuracy_decrease == 1


def test_decrease_metrics_on_fail_all_guards_true():
    ctx = TypingSessionContext()
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        6.0,
        100,
        95,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=0.5,
        speed_decrease=5,
        accuracy_decrease=1,
    )
    ctx.decrease_metrics_on_fail()
    assert ctx._key_stroke_min == 5.5
    assert ctx._speed_min == 95
    assert ctx._accuracy_min == 94
    # 373 行：降击后写回当前片指标
    assert ctx.get_slice_metrics(1)["key_stroke_min"] == 5.5


def test_decrease_metrics_on_fail_rounds_key_stroke():
    ctx = TypingSessionContext()
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        6.05,
        0,
        0,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=0.07,
    )
    ctx.decrease_metrics_on_fail()
    assert ctx._key_stroke_min == 5.98


def test_decrease_metrics_key_guard_false_only():
    """365->369 弧：击键下限小于降幅时不降击键，其余照降。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        0.5,
        100,
        95,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=1.0,
        speed_decrease=5,
        accuracy_decrease=1,
    )
    ctx.decrease_metrics_on_fail()
    assert ctx._key_stroke_min == 0.5
    assert ctx._speed_min == 95
    assert ctx._accuracy_min == 94


def test_decrease_metrics_speed_guard_false_only():
    """369->371 弧：速度下限为 0 时不降速度，其余照降。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        6.0,
        0,
        95,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=0.5,
        speed_decrease=5,
        accuracy_decrease=1,
    )
    ctx.decrease_metrics_on_fail()
    assert ctx._key_stroke_min == 5.5
    assert ctx._speed_min == 0
    assert ctx._accuracy_min == 94


def test_decrease_metrics_accuracy_guard_false_only():
    """371->373 弧：键准下限为 0 时不降键准，其余照降。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode(
        "abc",
        1,
        1,
        6.0,
        100,
        0,
        1,
        "retype",
        auto_decrease_enabled=True,
        key_stroke_decrease=0.5,
        speed_decrease=5,
        accuracy_decrease=1,
    )
    ctx.decrease_metrics_on_fail()
    assert ctx._key_stroke_min == 5.5
    assert ctx._speed_min == 95
    assert ctx._accuracy_min == 0


# ------------------------------------------------------------------
# session_context：指标存取越界 / 状态摘要 / 聚合 / 计数 / 回退
# ------------------------------------------------------------------


def test_restore_slice_metrics_in_range():
    """420 行：白盒改掉当前标量指标后，从当前片指标恢复。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abc", 1, 1, 6.0, 0, 0, 1, "retype")
    ctx._key_stroke_min = 9.0
    ctx.restore_slice_metrics(1)
    assert ctx._key_stroke_min == 6.0


def test_save_current_slice_metrics_out_of_range_is_noop():
    ctx = TypingSessionContext()
    ctx.save_current_slice_metrics()  # 413->exit：idx -1 越界
    assert ctx._slice_metrics == []
    ctx.setup_slice_mode("abc", 1, 1, 6.0, 0, 0, 1, "retype")
    before = [m.copy() for m in ctx._slice_metrics]
    ctx.set_slice_index(99)
    ctx.save_current_slice_metrics()
    assert ctx._slice_metrics == before


def test_restore_slice_metrics_out_of_range_is_noop():
    ctx = TypingSessionContext()
    ctx.restore_slice_metrics(5)  # 419->exit：空表越界
    assert ctx._key_stroke_min == 0.0
    ctx.setup_slice_mode("abc", 1, 1, 6.0, 0, 0, 1, "retype")
    ctx.restore_slice_metrics(99)
    assert ctx._key_stroke_min == 6.0


def test_get_slice_metrics_in_range_and_out_of_range():
    ctx = TypingSessionContext()
    assert ctx.get_slice_metrics(1) is None
    ctx.setup_slice_mode("abc", 1, 1, 6.0, 100, 95, 2, "retype")
    m = ctx.get_slice_metrics(1)
    assert m is not None
    assert m["key_stroke_min"] == 6.0
    assert m["speed_min"] == 100
    assert m["pass_count_min"] == 2
    assert ctx.get_slice_metrics(0) is None
    assert ctx.get_slice_metrics(99) is None


def test_get_slice_status_non_slice_returns_empty():
    ctx = TypingSessionContext()
    assert ctx.get_slice_status() == ""
    ctx.setup_network_session(text_id=7, source_key="net")
    assert ctx.get_slice_status() == ""


def test_get_slice_status_falls_back_to_previous_slice():
    """454-460 行：推进到第 2 片后，当前片无成绩时回退显示第 1 片成绩。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abc", 1, 1, 0, 0, 0, 1, "retype")
    ctx.collect_slice_result(
        {"speed": 80, "keyAccuracy": 95.5, "keyStroke": 5, "wrong_char_count": 0}
    )
    ctx.advance_slice()
    assert ctx.slice_index == 2
    status = ctx.get_slice_status()
    assert "第 2/3" in status
    assert "80CPM" in status
    assert "95.5%" in status


def test_get_slice_status_plain_after_advance_without_stats():
    """455->465 弧：推进到第 2 片且两片都无成绩时，回退分支条件亦假，
    落到末尾的纯进度行。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abc", 1, 1, 0, 0, 0, 1, "retype")
    ctx.advance_slice()
    assert ctx.slice_index == 2
    status = ctx.get_slice_status()
    assert status == "载文模式: 第 2/3 段"


def test_get_aggregate_data_none_without_stats():
    ctx = TypingSessionContext()
    assert ctx.get_aggregate_data() is None
    ctx.setup_slice_mode("ab", 1, 1, 0, 0, 0, 1, "retype")
    assert ctx.get_aggregate_data() is None


def test_get_slice_pass_count_out_of_range_returns_zero():
    ctx = TypingSessionContext()
    assert ctx.get_slice_pass_count() == 0


def test_reset_slice_pass_count_out_of_range_is_noop():
    ctx = TypingSessionContext()
    ctx.reset_slice_pass_count(3)  # 554->exit：空表越界
    assert ctx._slice_pass_counts == []
    ctx.setup_slice_mode("abc", 1, 1, 0, 0, 0, 1, "retype")
    ctx.reset_slice_pass_count(99)
    assert ctx._slice_pass_counts == [0, 0, 0]


def test_back_slice():
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abc", 1, 1, 0, 0, 0, 1, "retype")
    ctx.advance_slice()
    assert ctx.slice_index == 2
    ctx.back_slice()
    assert ctx.slice_index == 1
    assert ctx.phase == SessionPhase.READY
    ctx.back_slice()  # 已在第 1 片：守卫不成立，不动
    assert ctx.slice_index == 1


# ------------------------------------------------------------------
# char_stats_service：1076->1072 弧抖动锁定
# ------------------------------------------------------------------


def test_get_fastest_char_time_slower_second_char():
    """1076->1072 弧：第二字不比当前最快更快时跳过更新、继续循环。

    ADR-550 轮全量表该弧曾走完，本轮全量表抖掉——_session_dirty 是
    set，迭代顺序随进程哈希种子变化；白盒把它换成顺序受控的列表
    （本方法只做 in 判断与迭代），先快后慢，确定性走假分支。
    """
    service = CharStatsService(repository=NoopCharStatsRepository())
    service._session_cache["a"] = CharStat(char="a", total_ms=100.0, char_count=1)
    service._session_cache["b"] = CharStat(char="b", total_ms=200.0, char_count=1)
    service._session_dirty = ["a", "b"]  # type: ignore[assignment]
    assert service.get_fastest_char_time() == 0.1


# ------------------------------------------------------------------
# open_library_model：data() role 分支
# ------------------------------------------------------------------


def _e2(
    authority,
    entry_id,
    *,
    label=None,
    stype="ott-instance",
    repo="r1",
    title="",
    trust="",
    maxe=0,
    repo_id="",
):
    return {
        "entry_id": entry_id,
        "_authority": authority,
        "_source_label": label or authority,
        "_source_type": stype,
        "_repo_url": f"https://example.com/{repo}",
        "_repo_name": repo,
        "_repo_id": repo_id or f"repo-{authority}",
        "_repo_trust_state": trust,
        "_repo_max_entries": maxe,
        "title": title or entry_id,
    }


def _roles(m: OpenLibraryListModel) -> dict[str, int]:
    return {v.data().decode(): k for k, v in m.roleNames().items()}


def _model_two_groups() -> OpenLibraryListModel:
    m = OpenLibraryListModel()
    m.set_entries(
        [
            _e2("a", "1", label="甲", repo="r1", trust="verified", maxe=7),
            _e2("a", "2", label="甲", repo="r1", trust="verified", maxe=7),
            _e2(
                "b",
                "3",
                label="乙",
                stype="ott-rule",
                repo="r2",
                trust="untrusted",
                maxe=3,
            ),
        ]
    )
    # [H:a, E:1, E:2, H:b]：首组默认展开，第二组默认收起
    assert m.rowCount() == 4
    return m


def test_data_invalid_index_returns_none():
    m = _model_two_groups()
    assert m.data(QModelIndex()) is None
    assert m.data(m.index(99)) is None
    assert m.data(m.index(4)) is None
    # 带合法 role 时非法索引同样回 None（136 行守卫独立于 role 校验）：
    assert m.data(QModelIndex(), _roles(m)["kind"]) is None
    assert m.data(m.index(99), _roles(m)["kind"]) is None


def test_data_unknown_role_returns_none():
    m = _model_two_groups()
    assert m.data(m.index(0), 999999) is None


@pytest.mark.parametrize(
    ("role", "row", "expected"),
    [
        ("kind", 0, "header"),
        ("kind", 1, "entry"),
        ("groupKey", 0, "a"),
        ("groupKey", 3, "b"),
        ("name", 0, "甲"),
        ("name", 3, "乙"),
        ("repoId", 0, "repo-a"),
        ("repoId", 3, "repo-b"),
        ("repoUrl", 0, "https://example.com/r1"),
        ("repoUrl", 3, "https://example.com/r2"),
        ("sourceType", 0, "ott-instance"),
        ("sourceType", 3, "ott-rule"),
        ("trustState", 0, "verified"),
        ("trustState", 3, "untrusted"),
        ("onDemand", 0, False),
        ("onDemand", 3, True),
        ("count", 0, 2),
        ("count", 3, 1),
        ("maxEntries", 0, 7),
        ("maxEntries", 3, 3),
        ("expanded", 0, True),
        ("expanded", 3, False),
        ("entryId", 0, ""),
        ("entryId", 1, "1"),
    ],
)
def test_data_role_branches(role, row, expected):
    m = _model_two_groups()
    assert m.data(m.index(row), _roles(m)[role]) == expected


# ------------------------------------------------------------------
# open_library_model：槽 / 搜索 / 切换 / 只读属性
# ------------------------------------------------------------------


def test_set_entries_slot_accepts_list_and_none():
    m = OpenLibraryListModel()
    m.setEntries([_e2("a", "1")])
    assert m.rowCount() == 2
    m.setEntries(None)
    assert m.rowCount() == 0


def test_set_source_filter_same_value_is_noop():
    m = OpenLibraryListModel()
    m.set_entries([_e2("a", "1", label="甲"), _e2("b", "2", label="乙")])
    events = []
    m.modelReset.connect(lambda: events.append("counts"))
    m.setSourceFilter("乙")
    assert m.rowCount() == 2  # [H:b, E:2]
    assert len(events) == 1
    m.setSourceFilter("乙")  # 208 行：相同值早退，不重建
    assert m.rowCount() == 2
    assert len(events) == 1


def test_set_search_same_value_is_noop():
    m = OpenLibraryListModel()
    m.set_entries([_e2("a", "1", title="唐诗"), _e2("a", "2")])
    events = []
    m.modelReset.connect(lambda: events.append("counts"))
    m.setSearch("唐诗")
    assert len(events) == 1
    m.setSearch("唐诗")  # 216 行：相同值早退，不重建
    assert len(events) == 1


def test_set_search_active_to_active_rebuilds():
    """ADR-643：searchActive/searchActiveChanged 死面已删；活跃态内换词
    仍重建（modelReset）且行集随新词收窄，清词恢复全集。"""
    m = OpenLibraryListModel()
    m.set_entries([_e2("a", "1", title="唐诗"), _e2("a", "2", title="宋词")])
    events = []
    m.modelReset.connect(lambda: events.append("reset"))
    m.setSearch("唐诗")
    assert len(events) == 1
    assert m.rowCount() == 2  # [H:a, E:1]
    m.setSearch("宋词")
    assert len(events) == 2  # 换词仍重建
    assert m._search == "宋词"
    assert m.rowCount() == 2  # [H:a, E:2]：词确实换了
    m.setSearch("")
    assert len(events) == 3
    assert m.rowCount() == 3  # [H:a, E:1, E:2]


def test_is_expanded_slot():
    # ADR-643：isExpanded QML 槽无调用方已删，Python 侧 is_expanded 保留。
    m = _model_two_groups()
    assert m.is_expanded("a") is True
    assert m.is_expanded("b") is False
    assert m.is_expanded("missing") is False


def test_toggle_group_in_search_discard_path():
    """249 行：搜索态第二次切换把组从 _search_collapsed 里丢掉，重新展开。"""
    m = OpenLibraryListModel()
    m.set_entries(
        [_e2("a", "1", title="唐诗"), _e2("a", "2"), _e2("b", "3", title="唐诗二")]
    )
    m.setSearch("唐诗")
    assert m.rowCount() == 4  # [H:a, E:1, H:b, E:3]
    m.toggleGroup("a")  # 搜索态收起
    assert m.rowCount() == 3  # [H:a, H:b, E:3]
    m.toggleGroup("a")  # 249 行：丢掉收起态，重新展开
    assert m.rowCount() == 4  # [H:a, E:1, H:b, E:3]


class _FailingStore:
    def load_expanded(self):
        return {}

    def save_expanded(self, expanded):
        raise OSError("probe: disk full")


def test_toggle_group_save_failure_is_swallowed():
    m = OpenLibraryListModel(_FailingStore())
    m.set_entries([_e2("a", "1")])
    m.toggleGroup("a")  # 259-260 行：OSError 吞掉，不影响使用
    assert m.rowCount() == 1  # [H:a]：收起成功


def test_toggle_history_discard_path():
    m = OpenLibraryListModel()
    m.set_entries([_e2("r", str(i), stype="ott-rule") for i in range(3)])
    assert m.rowCount() == 3  # [H:r, E:0, Y:r]
    m.toggleHistory("r")
    assert m.rowCount() == 5  # [H:r, E:0, E:1, E:2, Y:r]
    m.toggleHistory("r")  # 266 行：丢掉展开态
    assert m.rowCount() == 3  # [H:r, E:0, Y:r]


def test_readonly_property_getters():
    # ADR-643：四个无 QML 读取方的计数/活跃属性已删，只剩 sourceLabels。
    m = OpenLibraryListModel()
    assert m.sourceLabels == []
    m.set_entries(
        [
            _e2("a", "1", label="甲"),
            _e2("a", "2", label="甲"),
            _e2("b", "3", label="乙"),
        ]
    )
    assert m.sourceLabels == ["甲", "乙"]
    m.setSearch("1")
    assert m.rowCount() == 2  # [H:a, E:1]：搜索收窄行集
    m.setSearch("")
    assert m.rowCount() == 4  # [H:a, E:1, E:2, H:b, E:3] 之外组 b 收起
