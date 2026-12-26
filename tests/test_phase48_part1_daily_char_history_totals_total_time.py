"""单字逐日轨迹汇总行总耗时（Phase 48-part1，见 ADR-243）。

缺口：Phase 36 起 build_daily_char_history 的区间 totals 已下发
total_ms（区间原值加总，1 位小数，与各日 totalMs 加总一致，非
avg_ms 反推），Phase 47-part1 补了逐日文本明细有记录天行的总耗时，
但同一展示区的区间汇总行 `onCharStatsDailyCharHistoryLoaded`
仍只给击键 / 错误 / 错误率 / 平均耗时四项——同均速不同总投入的
两区间在汇总行上仍只看得到相同的平均耗时，无法从汇总行本身
读出区间总投入；与 Phase 39 / 40 / 41 / 42 的 totals 行缺口同款，
只是位置在单字轨迹汇总行展示层。
本轮只补展示，不改后端：汇总行末追加“总耗时 Xms”，缺失
以 0 兜底（与报告 / 单日榜单 totals 行 `(totals.total_ms || 0)`
同款写法）；失败分支仍清空汇总行；折线图、区间图、总耗时图、
逐日文本明细、导出、排序与聚合口径均不动。
不联网、不启动 UI。
"""

import re
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_char_history,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "243-phase48-history-totals-total-time.md"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _loaded_body(qml: str) -> str:
    start = qml.index("function onCharStatsDailyCharHistoryLoaded")
    end = qml.index("function onCharStatsDailyCharHistoryFailed", start)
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


class TestTotalsLineCarriesTotalTime:
    def test_totals_line_appends_total_after_avg_with_fallback(self) -> None:
        body = _loaded_body(_read(SECTION))
        # 汇总行：平均之后、行末追加总耗时，缺失以 0 兜底。
        assert "平均耗时 %12ms，总耗时 %13ms" in body
        assert body.index("平均耗时 %12ms") < body.index("总耗时 %13ms")
        assert ".arg(_msDisplay(totals.total_ms))" in body
        # 参数顺序：avg_ms 之后紧跟 total_ms，不插队改旧顺序。
        assert re.search(
            r"\.arg\(_msDisplay\(totals\.avg_ms\)\)\s*\.arg\(_msDisplay\(totals\.total_ms\)\)",
            body,
        )
        # 汇总行函数体内总耗时恰出现一次，只进汇总行。
        assert body.count("总耗时") == 1

    def test_failed_branch_still_clears_totals_text(self) -> None:
        qml = _read(SECTION)
        start = qml.index("function onCharStatsDailyCharHistoryFailed")
        end = qml.index("function onCharStatsDailyCharHistoryExported", start)
        body = qml[start:end]
        assert "dailyCharHistoryTotalsText = " in body
        assert 'dailyCharHistoryTotalsText = ""' in body

    def test_card_description_mentions_totals_total_time(self) -> None:
        qml = _read(SECTION)
        assert "汇总行末尾追加总耗时" in qml
        # 既有展示区描述子串原样保留，不改写旧文案。
        assert "有记录天行末追加总耗时" in qml
        assert "当日总耗时图" in qml


class TestTotalsAlreadyCarriesTotalTime:
    def test_same_avg_different_total_intervals(self) -> None:
        # 同均速不同总投入的两区间：平均耗时同为 100.0ms，总耗时一高一低。
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-02", count=5, errors=0, total_ms=500.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-02")
        totals = result["totals"]
        assert totals["avg_ms"] == 100.0
        assert totals["total_ms"] == 1500.0
        # 原值取整口径：6 次 / 300.12ms 鉴别例，原值取整 300.1ms，
        # 不是 avg_ms（50.0ms）反推的 300.0ms。
        rows2 = [_row("2026-10-01", count=6, errors=0, total_ms=300.12)]
        result2 = build_daily_char_history(rows2, "的", "2026-10-01", "2026-10-01")
        assert result2["totals"]["avg_ms"] == 50.0
        assert result2["totals"]["total_ms"] == 300.1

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


class TestDocsSync:
    def test_adr_and_architecture_mention_phase48_part1(self) -> None:
        adr = _read(ADR)
        assert "Phase 48-part1" in adr
        assert "onCharStatsDailyCharHistoryLoaded" in adr
        assert "多设备水位同步" in adr
        assert "52dazi" in adr
        arch = _read(ARCH)
        assert "Phase 48-part1" in arch
