"""Phase 49 完成宣告收口门禁（见 ADR-246）。

审计 Phase 49 的既定范围是否全部落地：part1（ADR-245：每日趋势
文本明细逐日行总耗时展示——Phase 38 起 build_daily_totals 的
days 单日项已含 total_ms（当日原值加总，1 位小数，非 avg_ms
反推），当日总耗时分图已画出它，但同一展示区的逐日文本明细
`_formatDailyTrend` 每行仍只给击键 / 错误 / 错误率 / 平均耗时 /
当日字数五项，本轮只补文本明细：每行末追加“总耗时 Xms”，当日
字数之后、缺失以 0 兜底，字段为蛇形 total_ms（非单字轨迹的驼峰
totalMs）；空区间占位文案不动；卡片 description 同步追加一句；
后端生产代码零改动，折线图、分图、导出均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 49 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 49 的 ADR 是连续的——245（part1），本收口为 246。
"""

from pathlib import Path

from src.backend.domain.services.char_daily_report import build_daily_totals
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase49_part1_daily_trend_total_time_text.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

DAYS_KEYS = [
    "day",
    "distinct_chars",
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


def _trend_fn(qml: str) -> str:
    start = qml.index("function _formatDailyTrend(days)")
    end = qml.index("SettingSectionHeader", start)
    return qml[start:end]


def _loaded_body(qml: str) -> str:
    start = qml.index("function onCharStatsDailyTrendLoaded")
    end = qml.index("function onCharStatsDailyTrendFailed", start)
    return qml[start:end]


def _failed_body(qml: str) -> str:
    start = qml.index("function onCharStatsDailyTrendFailed")
    end = qml.index("function onCharStatsDailyTrendExported", start)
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


class TestPhase49Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(245)
        assert "每日趋势" in part1
        assert "_formatDailyTrend" in part1
        assert "total_ms" in part1
        closure = _read_adr(246)
        assert "完成" in closure
        assert "每日趋势" in closure
        assert "总耗时" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 49-part1 测试文件必须仍在"

    def test_architecture_declares_phase49_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 49 已收口完成" in arch
        assert "ADR-246" in arch


class TestDaysCarrierInvariants:
    def test_days_keys_exactly_seven_with_total_ms_last(self) -> None:
        result = build_daily_totals([_row("2026-10-01")])
        assert list(result[0].keys()) == DAYS_KEYS

    def test_same_avg_different_total_days(self) -> None:
        # 同均速不同总投入的两天：平均耗时同为 100.0ms，总耗时一高一低。
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-02", count=5, errors=0, total_ms=500.0),
        ]
        result = build_daily_totals(rows)
        assert result[0]["avg_ms"] == 100.0
        assert result[0]["total_ms"] == 1000.0
        assert result[1]["avg_ms"] == 100.0
        assert result[1]["total_ms"] == 500.0

    def test_days_total_ms_is_raw_value_not_avg_times_count(self) -> None:
        # 鉴别例（Phase 38 / 47 同款）：6 次 / 300.12ms，原值取整 300.1ms，
        # 不是 avg_ms（取整 50.0ms）反推的 300.0ms。
        result = build_daily_totals(
            [_row("2026-10-01", count=6, errors=0, total_ms=300.12)]
        )
        assert result[0]["avg_ms"] == 50.0
        assert result[0]["total_ms"] == 300.1

    def test_empty_input_yields_no_days(self) -> None:
        # 趋势无记录天本就不进列表：空输入产出空 days，不是“总耗时 0ms”的假行。
        assert build_daily_totals([]) == []


class TestTrendTextLineInvariants:
    def test_line_appends_total_after_distinct_chars_with_fallback(self) -> None:
        body = _trend_fn(_read(SECTION))
        # 行末：当日字数之后、总耗时，缺失以 0 兜底，字段为蛇形。
        assert '_countDisplay(d.distinct_chars) + "字、总耗时 "' in body
        assert '_msDisplay(d.total_ms) + "ms"' in body
        assert body.index('_countDisplay(d.distinct_chars) + "字') < body.index(
            "总耗时"
        )
        # 函数体内总耗时恰出现一次，只进文本明细行。
        assert body.count("总耗时") == 1
        # 既有五项顺序不动：击键 → 错误率 → 平均 → 字数 → 总耗时。
        assert body.index("次击键") < body.index("错误率")
        assert body.index("错误率") < body.index("平均")
        assert body.index("平均") < body.index('_countDisplay(d.distinct_chars) + "字')
        # 不错用单字轨迹的驼峰字段。
        assert "d.totalMs" not in body

    def test_empty_placeholder_unchanged(self) -> None:
        body = _trend_fn(_read(SECTION))
        assert "该区间内暂无日记录" in body


class TestLoadedFailedSemantics:
    def test_loaded_sets_days_and_text_from_formatter(self) -> None:
        body = _loaded_body(_read(SECTION))
        assert "dailyTrendDays = _cleanEntries(data.days, 366)" in body
        assert "dailyTrendText = _formatDailyTrend(data.days)" in body
        assert "dailyTrendLoaded = true" in body

    def test_failed_branch_clears_days_without_fake_total(self) -> None:
        body = _failed_body(_read(SECTION))
        assert "dailyTrendLoaded = false" in body
        assert "dailyTrendDays = []" in body
        # 失败分支不画成“总耗时 0ms”的假行。
        assert "总耗时" not in body

    def test_loaded_function_does_not_define_charts_or_export(self) -> None:
        body = _loaded_body(_read(SECTION))
        # 文本行函数只拼行与设 days：不画图、不导出。
        assert "Chart" not in body
        assert "export" not in body.lower()
        # 导出入口仍在失败分支之后，入口未被文本行改动吞掉。
        qml = _read(SECTION)
        assert (
            qml.index("function onCharStatsDailyTrendLoaded")
            < qml.index("function onCharStatsDailyTrendFailed")
            < qml.index("function onCharStatsDailyTrendExported")
        )


class TestUntouchedSurfaces:
    def test_card_description_mentions_trend_text_total_time(self) -> None:
        qml = _read(SECTION)
        assert "逐日文本明细每行末尾追加总耗时" in qml
        # 既有趋势卡描述子串原样保留，不改写旧文案。
        assert "无记录的天不进列表" in qml
        assert "当日总耗时" in qml

    def test_total_time_metric_chart_still_present(self) -> None:
        # Phase 38 的当日总耗时分图原样不动，文本行收口不顺手改它。
        qml = _read(SECTION)
        assert 'metricField: "total_ms"' in qml

    def test_trend_text_function_does_not_draw_or_export(self) -> None:
        body = _trend_fn(_read(SECTION))
        assert "Chart" not in body
        assert "export" not in body.lower()
