"""单字逐日轨迹文本明细总耗时（Phase 47-part1，见 ADR-241）。

缺口：Phase 36 起 build_daily_char_history 的单日项已下发 totalMs
（当日原值加总，1 位小数，非平均值反推），当日总耗时图也已画出
它，但逐日文本明细 `_formatDailyCharHistorySeries` 的有记录天行
仍只给击键 / 错误 / 错误率 / 平均耗时四项——同均速不同总投入的
两天在文本行上仍只看得到相同的平均耗时，无法从文本本身读出
当日总投入；与 Phase 43 / 45 / 46 的条目与卡片缺口同款，只是
位置在单字轨迹文本明细展示层。
本轮只补展示，不改后端：有记录天行末追加“总耗时 Xms”，缺失
以 0 兜底（与设置页三榜文本行 `(e.totalMs || 0)` 同款写法）；
无记录天仍为“无记录”，空 series 占位文案不动；折线图、区间图、
总耗时图、汇总行、导出、排序与聚合口径均不动。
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
ADR = REPO_ROOT / "docs" / "decisions" / "241-phase47-history-text-total-time.md"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _function_body(qml: str) -> str:
    start = qml.index("function _formatDailyCharHistorySeries")
    end = qml.index("function _formatDailyExportLedger", start)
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


class TestTextLineCarriesTotalTime:
    def test_recorded_line_appends_total_after_avg_with_fallback(self) -> None:
        body = _function_body(_read(SECTION))
        # 有记录天行：平均之后、行末之前追加总耗时，缺失以 0 兜底。
        assert "平均 " in body
        assert "总耗时 " in body
        assert body.index("平均 ") < body.index("总耗时 ")
        assert "_msDisplay(d.totalMs)" in body
        # 行格式：平均 Zms，总耗时 Wms，顺序固定，不进无记录分支。
        assert re.search(
            r"平均 \" \+ _msDisplay\(d\.avgMs\) \+ \"ms，总耗时 \" \+ _msDisplay\(d\.totalMs\) \+ \"ms\"",
            body,
        )

    def test_no_record_and_empty_branches_unchanged(self) -> None:
        body = _function_body(_read(SECTION))
        assert 'parts.push(_textValue(d.day) + "：无记录")' in body
        assert 'return qsTr("暂无轨迹（区间内无记录天）")' in body
        # 总耗时只出现在有记录天行，不进无记录分支与空占位。
        assert body.count("总耗时") == 1

    def test_card_description_mentions_total_time_in_text_detail(self) -> None:
        qml = _read(SECTION)
        assert "有记录天行末追加总耗时" in qml
        # 既有展示区描述子串原样保留，不改写旧文案。
        assert "正确字数折线图" in qml
        assert "当日总耗时图" in qml


class TestSeriesAlreadyCarriesTotalTime:
    def test_same_avg_different_total_days(self) -> None:
        # 同均速不同总投入的两天：平均耗时同为 100.0ms，总耗时一高一低。
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-02", count=5, errors=0, total_ms=500.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-02")
        series = result["series"]
        assert [day["avgMs"] for day in series] == [100.0, 100.0]
        assert [day["totalMs"] for day in series] == [1000.0, 500.0]
        # 原值取整口径：6 次 / 300.12ms 鉴别例，原值取整 300.1ms，
        # 不是 avgMs（50.0ms）反推的 300.0ms。
        rows2 = [_row("2026-10-01", count=6, errors=0, total_ms=300.12)]
        result2 = build_daily_char_history(rows2, "的", "2026-10-01", "2026-10-01")
        assert result2["series"][0]["avgMs"] == 50.0
        assert result2["series"][0]["totalMs"] == 300.1

    def test_placeholder_day_total_is_zero_not_text_total(self) -> None:
        rows = [_row("2026-10-01", count=10, errors=1, total_ms=1000.0)]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-03")
        assert result["series"][1]["hasRecord"] is False
        assert result["series"][1]["totalMs"] == 0.0


class TestDocsSync:
    def test_adr_and_architecture_mention_phase47_part1(self) -> None:
        adr = _read(ADR)
        assert "Phase 47-part1" in adr
        assert "_formatDailyCharHistorySeries" in adr
        assert "多设备水位同步" in adr
        assert "52dazi" in adr
        arch = _read(ARCH)
        assert "Phase 47-part1" in arch
