"""按日趋势文本明细逐日行总耗时（Phase 49-part1，见 ADR-245）。

缺口：Phase 38 起 build_daily_totals 的 days 单日项已下发
total_ms（当日原值加总，1 位小数，非 avg_ms 反推），当日总耗时
分图已画出它，但同一展示区的逐日文本明细 `_formatDailyTrend`
每行仍只给击键 / 错误 / 错误率 / 平均耗时 / 当日字数五项——
同均速不同总投入的两天在文本行上仍只看得到相同的平均耗时。
本轮只补展示，不改后端：每行末追加“总耗时 Xms”，缺失以 0 兜底
（字段为蛇形 total_ms，与趋势 days 项同款，不是单字轨迹的驼峰
totalMs）；空区间占位文案不动；折线图、分图、导出均不动。
不联网、不启动 UI。
"""

from pathlib import Path

from src.backend.domain.services.char_daily_report import build_daily_totals
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "245-phase49-daily-trend-text-total-time.md"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _trend_fn(qml: str) -> str:
    start = qml.index("function _formatDailyTrend(days)")
    end = qml.index("SettingSectionHeader", start)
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


class TestTrendTextCarriesTotalTime:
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

    def test_card_description_mentions_trend_text_total_time(self) -> None:
        qml = _read(SECTION)
        assert "逐日文本明细每行末尾追加总耗时" in qml
        # 既有趋势卡描述子串原样保留，不改写旧文案。
        assert "无记录的天不进列表" in qml
        assert "当日总耗时" in qml

    def test_adr_and_arch_reference_phase49(self) -> None:
        assert ADR.exists()
        assert "Phase 49-part1" in _read(ADR)
        assert "Phase 49-part1" in _read(ARCH)
        assert "ADR-245" in _read(ARCH)


class TestTotalsAlreadyCarriesTotalTime:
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
        # 原值取整口径：6 次 / 300.12ms 鉴别例，原值取整 300.1ms，
        # 不是 avg_ms（50.0ms）反推的 300.0ms。
        rows2 = [_row("2026-10-01", count=6, errors=0, total_ms=300.12)]
        result2 = build_daily_totals(rows2)
        assert result2[0]["avg_ms"] == 50.0
        assert result2[0]["total_ms"] == 300.1

    def test_empty_input_yields_no_days(self) -> None:
        assert build_daily_totals([]) == []
