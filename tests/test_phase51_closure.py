"""Phase 51 完成宣告收口门禁（见 ADR-250）。

审计 Phase 51 的既定范围是否全部落地：part1（ADR-249：个人中心
最近成绩表单场耗时列——历史记录自带单场耗时 time（秒，
SessionStat.time 经单调时钟累计），统计卡片已在 Phase 50-part1
下发总耗时，但最近成绩表（日期 / 段 / 速度 / 键准 / 字数）仍无
单场耗时：同速度不同耗时的两场在最近成绩表上看不出差别。本轮：
记录 time 经网关归一化已在最近 50 条记录里（Bridge / 快照 /
页面链路原样不动，后端零改动），只补展示——ProfileRecentResults
新增“耗时”列（表头末位、行末单元格），分档显示（<60 秒按秒、
<3600 秒按分钟、其余按小时，数值 1 位小数，与统计卡片总耗时
同款阈值与单位）；缺失 / 非法 / 负值以 "-" 兜底。既有五列顺序、
取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 51 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 51 的 ADR 是连续的——249（part1），本收口为 250。
"""

from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase51_part1_recent_results_time.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


class InMemoryTypingHistoryStore:
    def __init__(self, records=None):
        self.data = {"version": 1, "records": records or []}

    def load(self):
        return {
            "version": self.data.get("version", 1),
            "records": list(self.data.get("records", [])),
        }

    def save(self, data):
        self.data = data


def _record(**fields):
    record = {"date": "2026-11-05 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase51Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(249)
        assert "最近成绩" in part1
        assert "耗时" in part1
        assert "_formatSessionTime" in part1
        closure = _read_adr(250)
        assert "完成" in closure
        assert "最近成绩" in closure
        assert "耗时" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 51-part1 测试文件必须仍在"

    def test_architecture_declares_phase51_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 51 已收口完成" in arch
        assert "ADR-250" in arch


class TestSessionTimeCarrierInvariants:
    def test_same_speed_different_session_time(self) -> None:
        # 鉴别例：速度同为 100 字/分，300 秒与 1800 秒两场耗时一短一长。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=100.0, time=300.0, charNum=500))
        gateway.append_record(_record(speed=100.0, time=1800.0, charNum=3000))
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["time"] == 1800.0
        assert records[1]["time"] == 300.0

    def test_missing_invalid_time_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, time="bad"))
        gateway.append_record(_record(speed=80.0, time=None))
        records = gateway.get_records(50)
        assert [r["time"] for r in records] == [0.0, 0.0, 0.0]

    def test_negative_time_kept_by_gateway_guarded_by_formatter(self) -> None:
        # 负值不在网关层归零：归一化只接非法/缺失，显示侧
        # _formatSessionTime 的 seconds < 0 分支兜底 "-"（见下）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0, time=-30.0))
        assert gateway.get_records(50)[0]["time"] == -30.0
        code = _read(RECENT)
        assert (
            'if (seconds === undefined || seconds === null || seconds < 0) return "-";'
            in code
        )


class TestRecentResultsTimeColumn:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        # Phase 58-part1 演进：最近成绩表补单场错字列后为七列，
        # 错字列在耗时之后、表头末位（见 ADR-263）。
        # Phase 60-part1 演进：最近成绩表补单场正确字列后为八列，
        # 正确字列在错字之后、表头末位（见 ADR-267）。
        # Phase 65-part1 演进：最近成绩表补单场峰值速度列后为九列，
        # 峰值速度列在正确字之后、表头末位（见 ADR-277）。
        # Phase 68-part1 演进：最近成绩表补单场正确率列后为十列，
        # 正确率列在峰值速度之后、表头末位（见 ADR-283）。
        code = _read(RECENT)
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert 'text: qsTr("耗时")' in code
        assert 'text: qsTr("错字")' in code
        assert 'text: qsTr("正确字")' in code
        assert 'text: qsTr("峰值速度")' in code
        assert 'text: qsTr("正确率")' in code
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
            < code.index("id: hErr")
            < code.index("id: hCorrect")
            < code.index("id: hPeak")
            < code.index("id: hAccuracy")
        )

    def test_time_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        htime = code[code.index("id: hTime") :]
        assert "Layout.preferredWidth: 70" in htime[:400]
        assert "horizontalAlignment: Text.AlignRight" in htime[:400]

    def test_session_time_format_three_tiers_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatSessionTime(seconds)" in code
        assert (
            'if (seconds === undefined || seconds === null || seconds < 0) return "-";'
            in code
        )
        assert 'if (s < 60) return s.toFixed(1) + qsTr("秒");' in code
        assert 'if (s < 3600) return (s / 60).toFixed(1) + qsTr("分钟");' in code
        assert 'return (s / 3600).toFixed(1) + qsTr("小时");' in code
        # 非法字符串经 Number() 后 NaN，同样兜底 "-"。
        assert "isNaN(s)" in code

    def test_delegate_cell_at_row_end_reads_row_time(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatSessionTime(rowData.time) : "-"' in code
        # 行末单元格：字数单元格仍在耗时单元格之前。
        assert code.index('qsTr("字")') < code.index("_formatSessionTime(rowData.time)")
        # 耗时单元格与表头同宽同对齐。
        cell = code[code.index("_formatSessionTime(rowData.time)") - 400 :]
        assert "Layout.preferredWidth: 70" in cell
        assert "horizontalAlignment: Text.AlignRight" in cell


class TestRecentResultsBehaviourUntouched:
    def test_row_height_list_budget_and_zebra_untouched(self) -> None:
        code = _read(RECENT)
        assert "height: 36" in code
        assert "Math.min(count * 36, 240)" in code
        assert "index % 2 === 0" in code

    def test_key_accuracy_colouring_untouched(self) -> None:
        code = _read(RECENT)
        assert "if (ka >= 98) return" in code
        assert "if (ka >= 95) return" in code
        assert "systemSuccessColor" in code
        assert "systemAttentionColor" in code

    def test_right_click_copy_and_empty_state_untouched(self) -> None:
        code = _read(RECENT)
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        assert "visible: typingHistoryRecords.length === 0" in code

    def test_records_come_from_snapshot_not_direct_bridge(self) -> None:
        code = _read(RECENT)
        assert "property var typingHistoryRecords: []" in code
        # 耗时列不直绑桥接，记录仍走页面下发的快照；右键复制是动作类调用，例外。
        assert "appBridge.typingHistoryRecords" not in code
        snapshot = _read(SNAPSHOT)
        assert "property var typingHistoryRecords: []" in snapshot
        page = _read(PAGE)
        assert "typingHistoryRecords: profileSnapshot.typingHistoryRecords" in page


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_total_time_card_still_present(self) -> None:
        # Phase 50 的第七张总耗时卡片原样不动：最近成绩表只加列，不动卡片。
        code = _read(CARDS)
        assert "总耗时" in code

    def test_recent_results_does_not_touch_trend_or_export(self) -> None:
        code = _read(RECENT)
        # 头注释提及 ProfileTrendChart 只是约定引用，不实例化趋势图。
        assert "ProfileTrendChart {" not in code
        assert "export" not in code.lower()
