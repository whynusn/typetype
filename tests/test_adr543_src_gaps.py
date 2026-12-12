"""ADR-543: src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-542 轮，
hidden_files/coverage_adr542_src.txt）。五处均为 90%+ 近失模块，
各剩 1-7 处行缺失：

- session_stat.py 90%：__post_init__ 里 7 处负值钳制分支体
  （97/99/101/103/105/107/109 行）。
- catalog_entry.py 90%：_int 里 bool 判 0（27 行）与 float 取整
  （31 行）、matches 空串命中（109 行）。
- score_dto.py 90%：to_clipboard_text 峰值追加（171 行）、
  _limited_slow_chars 上限 <= 0 返回 []（200 行）、_render 峰值
  追加（249 行）与慢字追加（254-255 行）。
- char_daily_report.py 97%：check_day 非字符串拒收（32 行）与
  长度非 10 拒收（38 行）、单日榜单 low 分桶（149 行）与区间
  榜单 low 分桶（327 行）。
- in_memory_segment_provider.py 83%：get_segment 越界守卫
  return ""（12 行，start < 0 / length <= 0 / start >= len 三
  种子情形；其中 start >= len 一臂经切片语义本身恒为 ""，变异
  探针预期无操作，见“已知局限”）。

生产代码一字未动，只加测试锁定上述钳制/回退/分桶语义。
"""

import pytest

from src.backend.domain.services.char_daily_report import (
    build_daily_char_ranking,
    build_daily_range_ranking,
    check_day,
)
from src.backend.integration.in_memory_segment_provider import (
    InMemorySegmentProvider,
)
from src.backend.models.dto.catalog_entry import CatalogEntry
from src.backend.models.dto.score_dto import (
    ScoreSummaryDTO,
    ScoreSummaryItemDTO,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.session_stat import SessionStat


def _speed_item() -> ScoreSummaryItemDTO:
    return ScoreSummaryItemDTO(
        key="speed", label="速度", value=100.0, unit="字/分", value_format=".2f"
    )


def _low_error_row() -> DailyCharStat:
    # 错误率 3.0%：落在 (0, 5.0] low 桶（_BUCKET_LOW_MAX = 5.0），
    # 且 char_count 100 >= min_count 缺省 5，计入榜单与分桶。
    return DailyCharStat(
        day="2026-12-04",
        char="a",
        char_count=100,
        error_char_count=3,
        total_ms=1000.0,
    )


# ---------------------------------------------------------------------------
# session_stat.SessionStat.__post_init__：负值钳制（97/99/101/103/105/107/109 行）
# ---------------------------------------------------------------------------


def test_session_stat_negative_char_count_clamped_to_zero():
    assert SessionStat(char_count=-1).char_count == 0


def test_session_stat_negative_wrong_char_count_clamped_to_zero():
    assert SessionStat(wrong_char_count=-2).wrong_char_count == 0


def test_session_stat_negative_backspace_count_clamped_to_zero():
    assert SessionStat(backspace_count=-1).backspace_count == 0


def test_session_stat_negative_correction_count_clamped_to_zero():
    assert SessionStat(correction_count=-1).correction_count == 0


def test_session_stat_negative_first_char_time_clamped_to_zero():
    assert SessionStat(first_char_time=-0.5).first_char_time == 0.0


def test_session_stat_negative_fastest_char_time_clamped_to_zero():
    assert SessionStat(fastest_char_time=-1.0).fastest_char_time == 0.0


def test_session_stat_negative_longest_correct_streak_clamped_to_zero():
    assert SessionStat(longest_correct_streak=-3).longest_correct_streak == 0


# ---------------------------------------------------------------------------
# catalog_entry：_int bool/float 与 matches 空串（27/31/109 行）
# ---------------------------------------------------------------------------


def test_catalog_entry_repo_max_entries_bool_counts_as_zero():
    entry = CatalogEntry.from_dict({"_repo_max_entries": True})
    assert entry.repo.max_entries == 0


def test_catalog_entry_repo_max_entries_float_truncated_to_int():
    # ADR-723: 非整数 float 不截断冒充计数（与 _shape.count 同口径）
    entry = CatalogEntry.from_dict({"_repo_max_entries": 3.7})
    assert entry.repo.max_entries == 0
    entry = CatalogEntry.from_dict({"_repo_max_entries": 3.0})
    assert entry.repo.max_entries == 3


def test_catalog_entry_matches_empty_needle_always_true():
    entry = CatalogEntry.from_dict({"title": "abc"})
    assert entry.matches("") is True


# ---------------------------------------------------------------------------
# score_dto：峰值/慢字渲染分支（171/200/249/254-255 行）
# ---------------------------------------------------------------------------


def test_score_clipboard_text_includes_peak_when_positive():
    dto = ScoreSummaryDTO(
        items=[_speed_item()],
        peak_speed=120.0,
        peak_key_stroke=5.0,
        peak_code_length=2.0,
    )
    assert "峰值120.00/5.00/2.00" in dto.to_clipboard_text()


def test_score_clipboard_text_slow_chars_limit_zero_hides_slow_chars():
    dto = ScoreSummaryDTO(items=[_speed_item()], slow_chars=[("a", 1.5), ("b", 2.0)])
    assert "慢字" not in dto.to_clipboard_text(slow_chars_limit=0)


def test_score_plain_text_includes_peak_when_positive():
    dto = ScoreSummaryDTO(
        items=[_speed_item()],
        peak_speed=120.0,
        peak_key_stroke=5.0,
        peak_code_length=2.0,
    )
    assert "峰值: 120.00/5.00/2.00" in dto.to_plain_text()


def test_score_plain_text_includes_slow_chars_when_present():
    dto = ScoreSummaryDTO(items=[_speed_item()], slow_chars=[("a", 1.5), ("b", 2.0)])
    assert "慢字: b(2.0s), a(1.5s)" in dto.to_plain_text()


# ---------------------------------------------------------------------------
# char_daily_report：check_day 拒收与 low 分桶（32/38/149/327 行）
# ---------------------------------------------------------------------------


def test_check_day_rejects_non_string():
    with pytest.raises(ValueError, match="day must be YYYY-MM-DD string"):
        check_day(20261204)


def test_check_day_rejects_basic_format_length_not_ten():
    # "20261204" 能被 fromisoformat 解析（基本格式），但长度 8 != 10。
    with pytest.raises(ValueError, match="day must be YYYY-MM-DD"):
        check_day("20261204")


def test_daily_char_ranking_low_bucket_counts_small_error_rate():
    result = build_daily_char_ranking([_low_error_row()], "2026-12-04")
    assert result["error_rate_buckets"] == {
        "zero": 0,
        "low": 1,
        "medium": 0,
        "high": 0,
    }


def test_daily_range_ranking_low_bucket_counts_small_error_rate():
    result = build_daily_range_ranking([_low_error_row()], "2026-12-04", "2026-12-04")
    assert result["error_rate_buckets"] == {
        "zero": 0,
        "low": 1,
        "medium": 0,
        "high": 0,
    }


# ---------------------------------------------------------------------------
# in_memory_segment_provider.get_segment：越界守卫 return ""（12 行）
# ---------------------------------------------------------------------------


def test_in_memory_segment_negative_start_returns_empty():
    # (-1, 5)：无守卫时 _text[-1:4] == "c"，守卫必须返回 ""。
    assert InMemorySegmentProvider("abc").get_segment(-1, 5) == ""


def test_in_memory_segment_non_positive_length_returns_empty():
    provider = InMemorySegmentProvider("abc")
    assert provider.get_segment(0, 0) == ""
    assert provider.get_segment(0, -3) == ""
    # (0, -1)：无守卫时 _text[0:-1] == "ab"，守卫必须返回 ""。
    assert provider.get_segment(0, -1) == ""


def test_in_memory_segment_start_at_or_beyond_end_returns_empty():
    provider = InMemorySegmentProvider("abc")
    assert provider.get_segment(3, 1) == ""
    assert provider.get_segment(9, 1) == ""
