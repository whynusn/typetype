"""Phase 47 完成宣告收口门禁（见 ADR-242）。

审计 Phase 47 的既定范围是否全部落地：part1（ADR-241：单字逐日
轨迹文本明细总耗时展示——Phase 36 起 build_daily_char_history
的单日项已含 totalMs（当日原值加总，1 位小数，非平均值反推），
当日总耗时图也已画出它，本轮只补文本明细：有记录天行末追加
“总耗时 Xms”，缺失以 0 兜底；无记录天仍为“无记录”，空 series
占位文案不动；卡片 description 同步追加一句；后端生产代码零
改动，折线图、区间图、汇总行、导出均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 47 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 47 的 ADR 是连续的——241（part1），本收口为 242。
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
    REPO_ROOT / "tests/test_phase47_part1_daily_char_history_total_time_text.py"
)
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

SERIES_KEYS = [
    "day",
    "charCount",
    "errorCharCount",
    "errorRate",
    "avgMs",
    "minMs",
    "maxMs",
    "totalMs",
    "hasRecord",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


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


class TestPhase47Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(241)
        assert "单字" in part1
        assert "_formatDailyCharHistorySeries" in part1
        assert "totalMs" in part1
        closure = _read_adr(242)
        assert "完成" in closure
        assert "单字" in closure
        assert "总耗时" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 47-part1 测试文件必须仍在"

    def test_architecture_declares_phase47_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 47 已收口完成" in arch
        assert "ADR-242" in arch


class TestSeriesTotalMsInvariants:
    def test_series_keys_exactly_nine_with_total_after_max(self) -> None:
        result = build_daily_char_history(
            [_row("2026-10-01")], "的", "2026-10-01", "2026-10-01"
        )
        day = result["series"][0]
        assert list(day.keys()) == SERIES_KEYS
        assert day["hasRecord"] is True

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

    def test_total_ms_is_raw_value_not_avg_times_count(self) -> None:
        # 鉴别例（Phase 36 / 45 同款）：6 次 / 300.12ms，原值取整 300.1ms，
        # 不是 avgMs（取整 50.0ms）反推的 300.0ms。
        result = build_daily_char_history(
            [_row("2026-10-01", count=6, errors=0, total_ms=300.12)],
            "的",
            "2026-10-01",
            "2026-10-01",
        )
        assert result["series"][0]["avgMs"] == 50.0
        assert result["series"][0]["totalMs"] == 300.1

    def test_placeholder_and_out_of_scope_rows(self) -> None:
        rows = [
            _row("2026-10-01", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-01", char="是", count=99, errors=99, total_ms=9999.0),
            _row("2026-10-05", count=99, errors=99, total_ms=9999.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-03")
        series = result["series"]
        assert len(series) == 3
        assert series[0]["totalMs"] == 1000.0
        # 占位天 totalMs 本就是 0.0，但占位天不走有记录天行（见文本门禁）。
        assert series[1]["hasRecord"] is False
        assert series[1]["totalMs"] == 0.0
        assert series[2]["hasRecord"] is False


class TestTextLineInvariants:
    def test_recorded_line_appends_total_after_avg_with_fallback(self) -> None:
        body = _function_body(_read(SECTION))
        assert "平均 " in body
        assert "总耗时 " in body
        assert body.index("平均 ") < body.index("总耗时 ")
        assert "_msDisplay(d.totalMs)" in body
        assert re.search(
            r"平均 \" \+ _msDisplay\(d\.avgMs\) \+ \"ms，总耗时 \" \+ _msDisplay\(d\.totalMs\) \+ \"ms\"",
            body,
        )
        # 总耗时只出现在有记录天行，不进无记录分支与空占位。
        assert body.count("总耗时") == 1

    def test_no_record_and_empty_branches_unchanged(self) -> None:
        body = _function_body(_read(SECTION))
        assert 'parts.push(_textValue(d.day) + "：无记录")' in body
        assert 'return qsTr("暂无轨迹（区间内无记录天）")' in body
        # 无记录分支在总耗时出现之前：占位天不画“总耗时 0ms”。
        assert body.index("无记录") < body.index("总耗时 ")

    def test_card_description_mentions_total_in_text_detail(self) -> None:
        qml = _read(SECTION)
        assert "有记录天行末追加总耗时" in qml
        # 既有展示区描述子串原样保留，不改写旧文案。
        assert "正确字数折线图" in qml
        assert "当日总耗时图" in qml
        assert "无记录天明示" in qml


class TestUntouchedSurfaces:
    def test_text_function_does_not_touch_charts_or_export(self) -> None:
        body = _function_body(_read(SECTION))
        # 文本函数只拼行：不画图、不导出、不聚合、不改 totals。
        assert "Chart" not in body
        assert "export" not in body.lower()
        assert "totals" not in body
        # 导出账本函数仍在文本函数之后，入口未被文本改动吞掉。
        qml = _read(SECTION)
        assert qml.index("function _formatDailyCharHistorySeries") < qml.index(
            "function _formatDailyExportLedger"
        )

    def test_history_card_still_describes_charts(self) -> None:
        qml = _read(SECTION)
        assert "耗时区间图" in qml
        assert "错误率折线图" in qml
