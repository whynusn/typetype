"""Phase 48 完成宣告收口门禁（见 ADR-244）。

审计 Phase 48 的既定范围是否全部落地：part1（ADR-243：单字逐日
轨迹汇总行总耗时展示——Phase 36 起 build_daily_char_history
的区间 totals 已含 total_ms（区间原值加总，1 位小数，与各日
totalMs 加总一致，非 avg_ms 反推），Phase 47-part1 补了逐日
文本明细有记录天行的总耗时，但同一展示区的区间汇总行仍只给
击键 / 错误 / 错误率 / 平均耗时四项，本轮只补汇总行：行末追加
“总耗时 Xms”，平均之后、缺失以 0 兜底；失败分支仍清空汇总行；
卡片 description 同步追加一句；后端生产代码零改动，折线图、
区间图、逐日文本明细、导出均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 48 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 48 的 ADR 是连续的——243（part1），本收口为 244。
"""

import re
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_char_history,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PART1_TEST = (
    REPO_ROOT / "tests/test_phase48_part1_daily_char_history_totals_total_time.py"
)
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

TOTALS_KEYS = [
    "total_keystrokes",
    "total_errors",
    "error_rate",
    "avg_ms",
    "total_ms",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _loaded_body(qml: str) -> str:
    start = qml.index("function onCharStatsDailyCharHistoryLoaded")
    end = qml.index("function onCharStatsDailyCharHistoryFailed", start)
    return qml[start:end]


def _failed_body(qml: str) -> str:
    start = qml.index("function onCharStatsDailyCharHistoryFailed")
    end = qml.index("function onCharStatsDailyCharHistoryExported", start)
    return qml[start:end]


def _row(
    day: str,
    char: str = "的",
    count: int = 10,
    errors: int = 1,
    total_ms: float = 1000.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=100.0,
        max_ms=900.0,
    )


class TestPhase48Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(243)
        assert "单字" in part1
        assert "onCharStatsDailyCharHistoryLoaded" in part1
        assert "total_ms" in part1
        closure = _read_adr(244)
        assert "完成" in closure
        assert "单字" in closure
        assert "总耗时" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 48-part1 测试文件必须仍在"

    def test_architecture_declares_phase48_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 48 已收口完成" in arch
        assert "ADR-244" in arch


class TestTotalsCarrierInvariants:
    def test_totals_keys_exactly_five_with_total_ms_last(self) -> None:
        result = build_daily_char_history(
            [_row("2026-10-01")], "的", "2026-10-01", "2026-10-01"
        )
        assert list(result["totals"].keys()) == TOTALS_KEYS

    def test_same_avg_different_total_intervals(self) -> None:
        # 同均速不同总投入的两区间：平均耗时同为 100.0ms，总耗时一高一低。
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-02", count=5, errors=0, total_ms=500.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-02")
        assert result["totals"]["avg_ms"] == 100.0
        assert result["totals"]["total_ms"] == 1500.0

    def test_totals_total_ms_is_raw_value_not_avg_times_count(self) -> None:
        # 鉴别例（Phase 36 / 45 同款）：6 次 / 300.12ms，原值取整 300.1ms，
        # 不是 avg_ms（取整 50.0ms）反推的 300.0ms。
        result = build_daily_char_history(
            [_row("2026-10-01", count=6, errors=0, total_ms=300.12)],
            "的",
            "2026-10-01",
            "2026-10-01",
        )
        assert result["totals"]["avg_ms"] == 50.0
        assert result["totals"]["total_ms"] == 300.1

    def test_totals_total_ms_equals_sum_of_daily_total_ms(self) -> None:
        # 汇总行总耗时与各日总耗时图同源：区间 totals 等于各日 totalMs 之和。
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-02", count=5, errors=0, total_ms=500.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-03")
        daily_sum = round(sum(d["totalMs"] for d in result["series"]), 1)
        assert result["totals"]["total_ms"] == daily_sum == 1500.0

    def test_empty_interval_and_out_of_range_rows_excluded(self) -> None:
        result = build_daily_char_history([], "的", "2026-10-01", "2026-10-03")
        assert result["totals"]["total_ms"] == 0.0
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-09-30", count=10, errors=0, total_ms=9999.0),
            _row("2026-10-02", char="他", count=10, errors=0, total_ms=8888.0),
        ]
        result2 = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-01")
        assert result2["totals"]["total_ms"] == 1000.0


class TestTotalsLineInvariants:
    def test_totals_line_appends_total_after_avg_with_fallback(self) -> None:
        body = _loaded_body(_read(SECTION))
        # 汇总行：平均之后、行末追加总耗时，缺失以 0 兜底，十三项齐全。
        assert "平均耗时 %12ms，总耗时 %13ms" in body
        assert body.index("平均耗时 %12ms") < body.index("总耗时 %13ms")
        assert ".arg(_msDisplay(totals.total_ms))" in body
        # 参数顺序：avg_ms 之后紧跟 total_ms，不插队改旧顺序。
        assert re.search(
            r"\.arg\(_msDisplay\(totals\.avg_ms\)\)\s*\.arg\(_msDisplay\(totals\.total_ms\)\)",
            body,
        )
        assert body.count(".arg(") == 13
        # 汇总行函数体内总耗时恰出现一次，只进汇总行。
        assert body.count("总耗时") == 1

    def test_failed_branch_still_clears_totals_and_series(self) -> None:
        body = _failed_body(_read(SECTION))
        assert "dailyCharHistoryLoaded = false" in body
        assert 'dailyCharHistoryTotalsText = ""' in body
        assert 'dailyCharHistorySeriesText = ""' in body
        assert "dailyCharHistorySeries = []" in body
        # 失败分支不画成“总耗时 0ms”的假汇总。
        assert "总耗时" not in body

    def test_card_description_mentions_totals_total_time(self) -> None:
        qml = _read(SECTION)
        assert "汇总行末尾追加总耗时" in qml
        # 既有展示区描述子串原样保留，不改写旧文案。
        assert "有记录天行末追加总耗时" in qml
        assert "当日总耗时图" in qml
        assert "耗时区间图" in qml


class TestUntouchedSurfaces:
    def test_daily_text_detail_line_unchanged(self) -> None:
        # Phase 47-part1 的有记录天行格式原样不动，汇总行收口不顺手改它。
        qml = _read(SECTION)
        assert (
            '平均 " + _msDisplay(d.avgMs) + "ms，总耗时 " + _msDisplay(d.totalMs) + "ms"'
            in qml
        )

    def test_loaded_function_does_not_define_charts_or_export(self) -> None:
        body = _loaded_body(_read(SECTION))
        # 汇总行函数只拼行与设 series：不画图、不导出。
        assert "Chart" not in body
        assert "export" not in body.lower()
        # 导出入口仍在失败分支之后，入口未被汇总行改动吞掉。
        qml = _read(SECTION)
        assert (
            qml.index("function onCharStatsDailyCharHistoryLoaded")
            < qml.index("function onCharStatsDailyCharHistoryFailed")
            < qml.index("function onCharStatsDailyCharHistoryExported")
        )
