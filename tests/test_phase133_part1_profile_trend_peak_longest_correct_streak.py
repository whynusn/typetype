"""Phase 133-part1：个人中心趋势图峰值最长连对系列（见 ADR-413）。

背景：个人中心趋势图已在 Phase 52–105-part1 与 Phase 132-part1 下发四十八指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错），
但趋势图仍没有峰值最长连对指标：同总字数同总正确字数同平均正确字数同峰值正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数同平均正确字数同峰值正确字数同平均击键总数同峰值击键总数同总击键总数同平均最慢字耗时同平均最长连对同平均最长连错的
两天在趋势图上看不出峰值最长连对的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、峰值正确率同为
50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300、平均最长连对同为 25.0、平均最长连错同为 1.0，
一天两场单场最长连对为 38 与 12 字、一天两场单场最长连对均为 25 字，字数与总正确字数、平均正确字数、峰值正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、峰值错字、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时、平均最长连对、平均最长连错
四十八柱同高，峰值最长连对
38.0 与 25.0 仍需心算——前者单场峰值最长连对 38.0 字，后者单场峰值最长连对 25.0 字；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十八柱断言为
相同，只锁定峰值最长连对的辨别）。
峰值最长连对是周期内各场 longestCorrectStreak 原值的最大值（字，单场最长连对，
见 SessionStat.longest_correct_streak；与总耗时不同，总耗时由各场 time 原值求和，见 ADR-251；与平均最长连对同款字段、不同聚合，见 ADR-409；与峰值正确字数同款峰值口径，见 ADR-351）。
数据缺口：无——longestCorrectStreak 自 Phase 126-part1 起已进历史记录
（注册表 history_key 为 longestCorrectStreak，见 metrics.py；网关 _normalize_record 以 _safe_int 归一，见 ADR-403）；
旧记录（Phase 126 前落库）无此键，归一为 0，不影响最大值，见 ADR-413。
本轮：
TypingHistoryGateway 趋势四粒度（小时 / 天 / 周 / 月）逐周期新增
peakLongestCorrectStreak（周期内各场 longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期
为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时 timeSeconds——timeSeconds 是各场 time 原值的和（见 ADR-251），峰值最长连对是
各场最长连对的最高水平；缺失 / 非法 / 负值由 _safe_int 钳制为 0，不影响最大值，与平均正确字数同款守卫，见 ADR-257；复用 Phase 131 已收集的各粒度 longest_correct_streaks 列表，不新增声明 / 收集，新增 _max_longest_correct_streak 辅助函数）→ ProfileTrendChart 指标切换
补第四十九项“峰值最长连对”（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 /
总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对，缺省字数），同一柱状图按指标切换绘图值、轴上限（峰值最长连对
走自己的 max(5, ceil(max × 1.15))，与平均最长连错同款轴底 5、峰值量纲，无 100 封顶）与刻度格式（一位小数 "%.1f"，与平均最长连错同款；
平均峰值码长仍为两位小数 "%.2f"，计数指标仍为整数 "%d"）与柱色（峰值最长连对系列用主色）；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（typingHistoryDailyTrend 仍走快照下发，组件不直绑桥接）。

不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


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


class TestGatewayTrendCarriesPeakLongestCorrectStreak:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_all_four_granularities_carry_avg_key_stroke_count(self) -> None:
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "keyStrokeCount": 300,
                    "slowestCharTime": 2.0,
                    "longestWrongStreak": 38,
                    "longestCorrectStreak": 38,
                    "time": 120.0,
                    "wrongNum": 2,
                    "speed": 60.0,
                    "keyAccuracy": 80.0,
                    "peakSpeed": 120.0,
                    "keyStroke": 120,
                    "correctionCount": 7,
                    "backspaceCount": 7,
                    "biaoDingCount": 7,
                    "codeLength": 2.5,
                    "wordTypingRate": 42.5,
                    "peakCodeLength": 2.0,
                    "peakKeyStroke": 9.5,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 5,
                    "keyStrokeCount": 150,
                    "slowestCharTime": 1.0,
                    "longestWrongStreak": 25,
                    "longestCorrectStreak": 25,
                    "time": 60.0,
                    "wrongNum": 1,
                    "speed": 30.0,
                    "keyAccuracy": 90.0,
                    "peakSpeed": 90.0,
                    "keyStroke": 60,
                    "correctionCount": 3,
                    "backspaceCount": 3,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 30.0,
                    "peakCodeLength": 1.5,
                    "peakKeyStroke": 7.0,
                },
            ]
        )
        for period, expected_len in (
            ("hour", 24),
            ("day", 30),
            ("week", 12),
            ("month", 12),
        ):
            trend = gateway.get_trend(period)
            assert len(trend) == expected_len
            # Phase 93 演进：趋势项键集自 ADR-333 起恰三十五项，新增逐周期
            # avgBackspaces（周期内各场 backspaceCount 原值的均值，取整 1 位小数）。
            # Phase 94 演进：趋势项键集自 ADR-335 起恰三十六项，新增逐周期
            # peakBackspaces（周期内各场 backspaceCount 原值的最大值，取整 1 位小数）。
            # Phase 95 演进：趋势项键集自 ADR-337 起恰三十七项，新增逐周期
            # avgBiaoDings（周期内各场 biaoDingCount 原值的均值，取整 1 位小数）。
            # Phase 96 演进：趋势项键集自 ADR-339 起恰三十八项，新增逐周期
            # peakBiaoDings（周期内各场 biaoDingCount 原值的最大值，取整 1 位小数）。
            # Phase 97 演进：趋势项键集自 ADR-341 起恰三十九项，新增逐周期
            # avgTime（周期内各场 time 原值的均值，取整 1 位小数）。
            # Phase 98 演进：趋势项键集自 ADR-343 起恰四十项，新增逐周期
            # peakTime（周期内各场 time 原值的最大值，取整 1 位小数）。
            # Phase 99 演进：趋势项键集自 ADR-345 起恰四十一项，新增逐周期
            # avgChars（周期内各场 charNum 原值的均值，取整 1 位小数）。
            # Phase 100 演进：趋势项键集自 ADR-347 起恰四十二项，新增逐周期
            # peakChars（周期内各场 charNum 原值的最大值，取整 1 位小数）。
            # Phase 101 演进：趋势项键集自 ADR-349 起恰四十三项，新增逐周期
            # avgCorrectChars（周期内各场正确字数原值的均值，取整 1 位小数）。
            # Phase 102 演进：趋势项键集自 ADR-351 起恰四十四项，新增逐周期
            # avgKeyStrokeCount（周期内各场正确字数原值的最大值，取整 1 位小数）。
            # Phase 103 演进：趋势项键集自 ADR-353 起恰四十五项，新增逐周期
            # avgKeyStrokeCount（周期内各场 keyStrokeCount 原值的均值，取整 1 位小数）。
            # Phase 104 演进：趋势项键集自 ADR-355 起恰四十六项，新增逐周期
            # peakKeyStrokeCount（周期内各场击键总数原值的最大值，取整 1 位小数）。
            # Phase 105 演进：趋势项键集自 ADR-357 起恰四十七项，新增逐周期
            # totalKeyStrokeCount（周期内各场 keyStrokeCount 原值之和，取整 1 位小数）。
            # Phase 127 演进：趋势项键集自 ADR-401 起恰四十八项，新增逐周期
            # avgSlowestCharTime（周期内各场 slowestCharTime 原值的均值，取整 1 位小数）。
            # Phase 131 演进：趋势项键集自 ADR-409 起恰四十九项，新增逐周期
            # avgLongestCorrectStreak（周期内各场 longestCorrectStreak 原值的均值，取整 1 位小数）。
            # Phase 132 演进：趋势项键集自 ADR-411 起恰五十项，新增逐周期
            # avgLongestWrongStreak（周期内各场 longestWrongStreak 原值的均值，取整 1 位小数）。
            # Phase 133 演进：趋势项键集自 ADR-413 起恰五十一项，新增逐周期
            # peakLongestCorrectStreak（周期内各场 longestCorrectStreak 原值的最大值，取整 1 位小数）。
            assert all(
                set(item)
                == {
                    "date",
                    "period",
                    "chars",
                    "timeSeconds",
                    "errorChars",
                    "correctChars",
                    "accuracy",
                    "speed",
                    "maxSpeed",
                    "sessions",
                    "keyAccuracy",
                    "peakSpeed",
                    "avgPeakSpeed",
                    "avgAccuracy",
                    "keyStrokes",
                    "corrections",
                    "avgCorrections",
                    "peakCorrections",
                    "backspaces",
                    "avgBackspaces",
                    "peakBackspaces",
                    "biaoDings",
                    "avgBiaoDings",
                    "peakBiaoDings",
                    "avgTime",
                    "peakTime",
                    "avgChars",
                    "peakChars",
                    "avgCorrectChars",
                    "peakCorrectChars",
                    "avgKeyStrokeCount",
                    "peakKeyStrokeCount",
                    "totalKeyStrokeCount",
                    "avgSlowestCharTime",
                    "avgLongestCorrectStreak",
                    "avgLongestWrongStreak",
                    "peakLongestCorrectStreak",
                    "avgCodeLength",
                    "avgWordTypingRate",
                    "peakCodeLength",
                    "avgPeakCodeLength",
                    "peakKeyStroke",
                    "avgPeakKeyStroke",
                    "avgKeyStroke",
                    "avgEffectiveSpeed",
                    "peakEffectiveSpeed",
                    "peakAccuracy",
                    "peakWordTypingRate",
                    "peakKeyAccuracy",
                    "avgErrorChars",
                    "peakErrorChars",
                }
                for item in trend
            )

    def test_peak_longest_correct_streak_is_max_of_session_longest_correct_streaks_per_period(
        self,
    ) -> None:
        # 鉴别例：两天字数同为 200、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、
        # 最高速度同为 100.0、总错误字数同为 100、平均码长同为 2.00、平均打词率同为 50.0、峰值码长（最小值）同为 1.50、平均峰值码长同为
        # 1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为 12.0、平均击键同为
        # 10.0、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、
        # 峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300、平均最长连对同为 25.0、平均最长连错同为 1.0，一天两场单场最长连对为
        # 38 与 12 字、一天两场单场最长连对均为 25 字——chars、avgCorrectChars、peakCorrectChars、avgTime、peakTime、accuracy、speed、maxSpeed、errorChars、correctChars、
        # avgCodeLength、avgWordTypingRate、peakCodeLength、avgPeakCodeLength、peakSpeed、avgPeakSpeed、peakKeyStroke、avgPeakKeyStroke、avgKeyStroke、avgAccuracy、avgEffectiveSpeed、peakEffectiveSpeed、peakWordTypingRate、keyAccuracy、avgCorrections、peakCorrections、avgBackspaces、peakBackspaces、avgBiaoDings、peakBiaoDings、avgErrorChars、peakErrorChars、avgChars、peakChars、peakAccuracy、peakKeyAccuracy、avgKeyStrokeCount、peakKeyStrokeCount、totalKeyStrokeCount、avgLongestCorrectStreak、avgLongestWrongStreak
        # 四十八柱同高，peakLongestCorrectStreak 38.0 与 25.0 不再同高；
        # 周期取各场 longestCorrectStreak 原值的最大值（不是总耗时——两天总耗时同为 160.0，峰值最长连对 38.0 与 25.0 不同；不是平均耗时——两天平均耗时同为 80.0；不是平均击键——两天平均击键同为 10.0；不是总击键总数——两天总击键总数同为 300；不是平均最长连对——两天平均最长连对同为 25.0，峰值 38.0 与 25.0 不同；不是平均最长连错——两天平均最长连错同为 1.0）。
        # 注：两天场次相同（2 与 2），故总击键数（20 与 20）、总修正次数（14 与 14）、
        # 总退格次数（14 与 14）、总标顶次数（14 与 14）与总耗时（160.0 与 160.0）随之相同。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 80.0,
                    "wrongNum": 50,
                    "speed": 100.0,
                    "keyAccuracy": 80.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 200,
                    "slowestCharTime": 1.2,
                    "longestCorrectStreak": 38,
                    "longestWrongStreak": 1,
                    "correctionCount": 7,
                    "backspaceCount": 7,
                    "biaoDingCount": 7,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 120.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 100,
                    "time": 80.0,
                    "wrongNum": 50,
                    "speed": 100.0,
                    "keyAccuracy": 80.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 100,
                    "slowestCharTime": 1.2,
                    "longestCorrectStreak": 12,
                    "longestWrongStreak": 1,
                    "correctionCount": 7,
                    "backspaceCount": 7,
                    "biaoDingCount": 7,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 120.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 80.0,
                    "wrongNum": 50,
                    "speed": 100.0,
                    "keyAccuracy": 80.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 200,
                    "slowestCharTime": 1.2,
                    "longestCorrectStreak": 25,
                    "longestWrongStreak": 1,
                    "correctionCount": 7,
                    "backspaceCount": 7,
                    "biaoDingCount": 7,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 120.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "time": 80.0,
                    "wrongNum": 50,
                    "speed": 100.0,
                    "keyAccuracy": 80.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 100,
                    "slowestCharTime": 1.2,
                    "longestCorrectStreak": 25,
                    "longestWrongStreak": 1,
                    "correctionCount": 7,
                    "backspaceCount": 7,
                    "biaoDingCount": 7,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 120.0,
                    "peakKeyStroke": 12.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 200
        assert trend[-2]["accuracy"] == trend[-1]["accuracy"] == 50.0
        assert trend[-2]["speed"] == trend[-1]["speed"] == 100.0
        assert trend[-2]["maxSpeed"] == trend[-1]["maxSpeed"] == 100.0
        assert trend[-2]["errorChars"] == trend[-1]["errorChars"] == 100
        assert trend[-2]["correctChars"] == trend[-1]["correctChars"] == 100
        assert trend[-2]["avgCodeLength"] == trend[-1]["avgCodeLength"] == 2.0
        assert trend[-2]["avgWordTypingRate"] == trend[-1]["avgWordTypingRate"] == 50.0
        assert trend[-2]["peakCodeLength"] == trend[-1]["peakCodeLength"] == 1.5
        assert trend[-2]["avgPeakCodeLength"] == trend[-1]["avgPeakCodeLength"] == 1.5
        assert trend[-2]["peakSpeed"] == trend[-1]["peakSpeed"] == 120.0
        assert trend[-2]["avgPeakSpeed"] == trend[-1]["avgPeakSpeed"] == 120.0
        assert trend[-2]["peakKeyStroke"] == trend[-1]["peakKeyStroke"] == 12.0
        assert trend[-2]["avgPeakKeyStroke"] == trend[-1]["avgPeakKeyStroke"] == 12.0
        assert trend[-2]["avgKeyStroke"] == trend[-1]["avgKeyStroke"] == 10.0
        assert trend[-2]["avgAccuracy"] == trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == trend[-1]["avgEffectiveSpeed"] == 50.0
        assert (
            trend[-2]["peakWordTypingRate"] == trend[-1]["peakWordTypingRate"] == 50.0
        )
        assert trend[-2]["keyAccuracy"] == trend[-1]["keyAccuracy"] == 80.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 7.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 7.0
        assert trend[-2]["avgBackspaces"] == trend[-1]["avgBackspaces"] == 7.0
        assert trend[-2]["peakBackspaces"] == trend[-1]["peakBackspaces"] == 7.0
        assert trend[-2]["avgBiaoDings"] == trend[-1]["avgBiaoDings"] == 7.0
        assert trend[-2]["peakBiaoDings"] == trend[-1]["peakBiaoDings"] == 7.0
        assert trend[-2]["avgTime"] == trend[-1]["avgTime"] == 80.0
        assert trend[-2]["peakTime"] == trend[-1]["peakTime"] == 80.0
        assert trend[-2]["sessions"] == 2
        assert trend[-1]["sessions"] == 2
        assert trend[-2]["keyStrokes"] == 20
        assert trend[-1]["keyStrokes"] == 20
        assert trend[-2]["corrections"] == 14
        assert trend[-1]["corrections"] == 14
        assert trend[-2]["backspaces"] == 14
        assert trend[-1]["backspaces"] == 14
        assert trend[-2]["biaoDings"] == 14
        assert trend[-1]["biaoDings"] == 14
        assert trend[-2]["avgErrorChars"] == 50.0
        assert trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["peakErrorChars"] == 50.0
        assert trend[-1]["peakErrorChars"] == 50.0
        assert trend[-2]["timeSeconds"] == 160.0
        assert trend[-1]["timeSeconds"] == 160.0
        assert trend[-2]["avgChars"] == 100.0
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-2]["peakChars"] == 100.0
        assert trend[-1]["peakChars"] == 100.0
        assert trend[-2]["avgCorrectChars"] == 50.0
        assert trend[-1]["avgCorrectChars"] == 50.0
        assert trend[-2]["peakCorrectChars"] == 50.0
        assert trend[-1]["peakCorrectChars"] == 50.0
        assert trend[-2]["peakAccuracy"] == 50.0
        assert trend[-1]["peakAccuracy"] == 50.0
        assert trend[-2]["peakKeyAccuracy"] == 80.0
        assert trend[-1]["peakKeyAccuracy"] == 80.0
        assert trend[-2]["peakEffectiveSpeed"] == 50.0
        assert trend[-1]["peakEffectiveSpeed"] == 50.0
        assert trend[-2]["avgKeyStrokeCount"] == 150.0
        assert trend[-1]["avgKeyStrokeCount"] == 150.0
        assert trend[-2]["peakKeyStrokeCount"] == 200.0
        assert trend[-1]["peakKeyStrokeCount"] == 200.0
        assert trend[-2]["totalKeyStrokeCount"] == 300.0
        assert trend[-1]["totalKeyStrokeCount"] == 300.0
        assert trend[-2]["avgLongestCorrectStreak"] == 25.0
        assert trend[-1]["avgLongestCorrectStreak"] == 25.0
        assert trend[-2]["avgLongestWrongStreak"] == 1.0
        assert trend[-1]["avgLongestWrongStreak"] == 1.0
        assert trend[-2]["avgSlowestCharTime"] == 1.2
        assert trend[-1]["avgSlowestCharTime"] == 1.2
        # 峰值 = 单场最大值：[38, 12] → 38.0；[25, 25] → 25.0。
        assert trend[-2]["peakLongestCorrectStreak"] == 38.0
        assert trend[-1]["peakLongestCorrectStreak"] == 25.0
        assert isinstance(trend[-1]["peakLongestCorrectStreak"], float)
        # 峰值恒 ≥ 同周期平均最长连对（38.0 ≥ 25.0；25.0 ≥ 25.0，两场打平时峰值与均值相等）。
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            >= trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"]
            >= trend[-1]["avgLongestCorrectStreak"]
        )
        # 峰值恒 ≤ 单场最长连对之和（38.0 ≤ 50.0；25.0 ≤ 50.0）。
        assert trend[-2]["peakLongestCorrectStreak"] <= 50.0
        assert trend[-1]["peakLongestCorrectStreak"] <= 50.0
        # 不是单场最长连对之和（38.0 ≠ 50.0；25.0 ≠ 50.0）。
        assert trend[-2]["peakLongestCorrectStreak"] != 50.0
        assert trend[-1]["peakLongestCorrectStreak"] != 50.0
        # 不是总耗时：两天总耗时同为 160.0，峰值最长连对 38.0 与 25.0 不同。
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["timeSeconds"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["timeSeconds"]
        # 不是平均耗时：两天平均耗时同为 80.0，峰值最长连对 38.0 与 25.0 不同。
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgTime"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgTime"]
        # 不是平均击键：两天平均击键同为 10.0，峰值最长连对 38.0 与 25.0 不同。
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgKeyStroke"]
        # 不是平均修正次数：两天平均修正次数同为 7.0，峰值最长连对 38.0 与 25.0 不同。
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgCorrections"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgCorrections"]
        # 不是平均最长连对：第一天峰值 38.0 与均值 25.0 不同（第二天两场打平，峰值与均值相等，见上）。
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            != trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"]
            == trend[-1]["avgLongestCorrectStreak"]
        )
        # 不是平均最长连错：两天平均最长连错同为 1.0，峰值最长连对 38.0 与 25.0 不同。
        assert (
            trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgLongestWrongStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgLongestWrongStreak"]
        )
        # 不是平均最慢字耗时：两天平均最慢字耗时同为 1.2，峰值最长连对 38.0 与 25.0 不同。
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgSlowestCharTime"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgSlowestCharTime"]
        # 不是峰值最长连错：本轮不做 peakLongestWrongStreak，趋势项键集中无此键。
        assert "peakLongestWrongStreak" not in trend[-1]

    def test_peak_longest_correct_streak_zero_when_no_records(self) -> None:
        gateway = self._gateway([])
        trend = gateway.get_trend("day")
        assert all(item["avgKeyStrokeCount"] == 0.0 for item in trend)
        assert all(item["correctChars"] == 0 for item in trend)
        assert all(item["peakLongestCorrectStreak"] == 0.0 for item in trend)

    def test_peak_longest_correct_streak_ignores_invalid_sessions(self) -> None:
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，不影响最大值，与总量
        # chars 的守卫相同——总量亦用 _safe_int 累加，见 ADR-253，
        # 非法场对总量与峰值均贡献 0；峰值取整 1 位小数；无有效场的周期为 0.0；字数为 0 的场仍计入收集——
        # 0 场不影响最大值（2026-07-07 两场 36 与 0，峰值 36.0 而非均值 18.0），
        # 本测试锁定该差异（与均值不同，均值 0 场拉低，见 ADR-409；峰值 0 场不影响最大值，见 ADR-351）。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-06 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": -1,
                },
                {
                    "date": "2026-07-06 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": "bad",
                },
                {
                    "date": "2026-07-06 12:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-07 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 36,
                },
                {
                    "date": "2026-07-07 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 40,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 40,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 11,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 41,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 20,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 20,
                },
            ]
        )
        trend = gateway.get_trend("day")
        # 峰值 = 单场最大值：全负 / 非法单场归 0 后峰值为 0.0；[36, 0] → 36.0；[40, 40, 41] → 41.0；[20, 20] → 20.0。
        assert trend[-4]["peakLongestCorrectStreak"] == 0.0
        assert trend[-3]["peakLongestCorrectStreak"] == 36.0
        assert trend[-2]["peakLongestCorrectStreak"] == 41.0
        assert trend[-1]["peakLongestCorrectStreak"] == 20.0
        # 峰值恒 ≥ 同周期平均最长连对（0.0 ≥ 0.0；36.0 ≥ 18.0；41.0 ≥ 40.3；20.0 ≥ 20.0）。
        assert (
            trend[-4]["peakLongestCorrectStreak"]
            >= trend[-4]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-3]["peakLongestCorrectStreak"]
            >= trend[-3]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            >= trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"]
            >= trend[-1]["avgLongestCorrectStreak"]
        )
        # 0 场不拉低峰值（2026-07-07 两场 36 与 0，峰值 36.0、均值 18.0，两者不同）。
        assert trend[-3]["avgLongestCorrectStreak"] == 18.0
        assert (
            trend[-3]["peakLongestCorrectStreak"]
            != trend[-3]["avgLongestCorrectStreak"]
        )
        # 峰值恒 ≤ 单场最长连对之和（36.0 ≤ 36.0；41.0 ≤ 121.0；20.0 ≤ 40.0）。
        assert trend[-3]["peakLongestCorrectStreak"] <= 36.0
        assert trend[-2]["peakLongestCorrectStreak"] <= 121.0
        assert trend[-1]["peakLongestCorrectStreak"] <= 40.0
        # 不是单场最长连对之和（41.0 ≠ 121.0；20.0 ≠ 40.0）。
        assert trend[-2]["peakLongestCorrectStreak"] != 121.0
        assert trend[-1]["peakLongestCorrectStreak"] != 40.0
        # 对照：同一批记录的总字数为 30 / 20 / 31 / 20——
        # 非法场贡献 0、合法场相加（2026-07-06 全非法 longestCorrectStreak 故峰值 0.0，但字数仍为 30）；
        # 同一批记录的平均正确字数为 10.0 / 10.0 / 10.3 / 10.0——
        # 0 场拉低均值（18.0），与峰值最长连对同款字段、不同聚合。
        assert trend[-4]["chars"] == 30
        assert trend[-4]["correctChars"] == 30
        assert trend[-3]["correctChars"] == 20
        assert trend[-2]["correctChars"] == 31
        assert trend[-1]["correctChars"] == 20
        assert trend[-3]["chars"] == 20
        assert trend[-2]["chars"] == 31
        assert trend[-1]["chars"] == 20
        assert trend[-4]["avgCorrectChars"] == 10.0
        assert trend[-3]["avgCorrectChars"] == 10.0
        assert trend[-2]["avgCorrectChars"] == 10.3
        assert trend[-1]["avgCorrectChars"] == 10.0

    def test_peak_longest_correct_streak_clamps_negative_to_zero(self) -> None:
        # 单场 longestCorrectStreak 为负值时钳制为 0，不影响最大值（与峰值正确字数
        # 同款守卫，见 ADR-351），不是负值：2026-07-08 两场 longestCorrectStreak -5
        # 与 40，钳制后两场为 0 与 40，峰值 40.0；2026-07-09 两场 longestCorrectStreak -5
        # 与 -3，全负钳制后两场均为 0，峰值 0.0；未钳制的原值最大值
        # 为 -3.0，本测试锁定钳制后的 0.0（与未钳制区分）。
        # 缺失 longestCorrectStreak 视为 0（见非法场测试）。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": -5,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": 40,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": -5,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestCorrectStreak": -3,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["peakLongestCorrectStreak"] == 40.0
        assert trend[-1]["peakLongestCorrectStreak"] == 0.0
        assert isinstance(trend[-1]["peakLongestCorrectStreak"], float)
        assert trend[-2]["chars"] == 20
        assert trend[-1]["chars"] == 20
        assert trend[-2]["correctChars"] == 20
        assert trend[-1]["correctChars"] == 20
        # 峰值是钳制后原值的最大值（max(0, 40) = 40.0；max(0, 0) = 0.0），与未钳制最大值 -3.0 不同。
        assert trend[-1]["peakLongestCorrectStreak"] != -3.0
        # 对照：钳制后均值（(0 + 40) / 2 = 20.0；(0 + 0) / 2 = 0.0），峰值 40.0 与均值 20.0 不同。
        assert trend[-2]["avgLongestCorrectStreak"] == 20.0
        assert trend[-1]["avgLongestCorrectStreak"] == 0.0
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            != trend[-2]["avgLongestCorrectStreak"]
        )

    def test_peak_longest_correct_streak_is_not_total(self) -> None:
        # 峰值最长连对是各场 longestCorrectStreak 原值的最大值，不是单场最长连对之和，
        # 也不是总击键数、不是平均耗时、不是平均击键、不是平均修正次数：
        # 两天周期速度同为 60.0、总耗时同为 180.0、平均耗时同为 60.0，一天三场单场最长连对为 38、12、0、一天三场
        # 单场最长连对为 6、6、6，speed 与 timeSeconds 与 avgTime
        # 同高，peakLongestCorrectStreak 38.0 与 6.0 不同——
        # 0 场不影响最大值（第一天若无 38 场峰值为 12.0，计入 38 场后为 38.0）；
        # 峰值只取单场原值的最大值。
        # 注：两天场次相同（3 与 3），总耗时与平均耗时随之相同（180.0 与 180.0、
        # 60.0 与 60.0），那是另一组总量与均值指标；本测试只断言峰值最长连对
        # 与总量 / 总击键数 / 平均耗时 / 平均击键 / 平均修正次数的区分。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 300,
                    "longestCorrectStreak": 38,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 0,
                    "longestCorrectStreak": 12,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 0,
                    "longestCorrectStreak": 0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestCorrectStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestCorrectStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestCorrectStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["speed"] == trend[-1]["speed"] == 60.0
        assert trend[-2]["timeSeconds"] == trend[-1]["timeSeconds"] == 180.0
        assert trend[-2]["biaoDings"] == trend[-1]["biaoDings"] == 12
        assert trend[-2]["avgBiaoDings"] == trend[-1]["avgBiaoDings"] == 4.0
        assert trend[-2]["peakBiaoDings"] == trend[-1]["peakBiaoDings"] == 9.0
        assert trend[-2]["avgTime"] == trend[-1]["avgTime"] == 60.0
        assert trend[-2]["chars"] == 300
        assert trend[-1]["chars"] == 300
        assert trend[-2]["correctChars"] == 150
        assert trend[-1]["correctChars"] == 150
        assert trend[-2]["avgErrorChars"] == 50.0
        assert trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["avgChars"] == 100.0
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-2]["avgCorrectChars"] == 50.0
        assert trend[-1]["avgCorrectChars"] == 50.0
        assert trend[-2]["avgAccuracy"] == 50.0
        assert trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == 30.0
        assert trend[-1]["avgEffectiveSpeed"] == 30.0
        assert trend[-2]["peakEffectiveSpeed"] == 30.0
        assert trend[-1]["peakEffectiveSpeed"] == 30.0
        assert trend[-2]["keyStrokes"] == 30
        assert trend[-1]["keyStrokes"] == 30
        assert trend[-2]["avgKeyStrokeCount"] == 100.0
        assert trend[-1]["avgKeyStrokeCount"] == 50.0
        assert trend[-2]["avgLongestCorrectStreak"] == 16.7
        assert trend[-1]["avgLongestCorrectStreak"] == 6.0
        assert trend[-2]["avgLongestWrongStreak"] == 0.0
        assert trend[-1]["avgLongestWrongStreak"] == 0.0
        assert trend[-2]["peakLongestCorrectStreak"] == 38.0
        assert trend[-1]["peakLongestCorrectStreak"] == 6.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 5.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 5.0
        # 峰值恒 ≥ 同周期平均最长连对（38.0 ≥ 16.7；6.0 ≥ 6.0）、恒 ≤ 单场最长连对之和（38.0 ≤ 50.0；6.0 ≤ 18.0）。
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            >= trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"]
            >= trend[-1]["avgLongestCorrectStreak"]
        )
        assert trend[-2]["peakLongestCorrectStreak"] <= 50.0
        assert trend[-1]["peakLongestCorrectStreak"] <= 18.0
        # 不是单场最长连对之和（第一天峰值 38.0、和 50.0；第二天峰值 6.0、和 18.0）、不是总击键数
        # （两天总击键数同为 30，峰值最长连对 38.0 与 6.0）、不是平均耗时
        # （两天峰值最长连对 38.0 与 6.0、平均耗时 60.0）、不是平均击键
        # （两天峰值最长连对 38.0 与 6.0、平均击键 10.0）、不是平均修正次数
        # （两天峰值最长连对 38.0 与 6.0、平均修正次数 5.0）、不是平均最长连对
        # （第一天峰值 38.0、均值 16.7）、不是平均最长连错（两天平均最长连错同为 0.0）。
        assert trend[-2]["peakLongestCorrectStreak"] != 50.0
        assert trend[-1]["peakLongestCorrectStreak"] != 18.0
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["keyStrokes"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["keyStrokes"]
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgTime"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgTime"]
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgKeyStroke"]
        assert trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgCorrections"]
        assert trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgCorrections"]
        assert (
            trend[-2]["peakLongestCorrectStreak"]
            != trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-2]["peakLongestCorrectStreak"] != trend[-2]["avgLongestWrongStreak"]
        )
        assert (
            trend[-1]["peakLongestCorrectStreak"] != trend[-1]["avgLongestWrongStreak"]
        )


class TestTrendChartPeakLongestCorrectStreakMetricToggle:
    def test_metric_selector_has_forty_nine_items_and_defaults_to_chars(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        assert 'SegmentedItem { text: qsTr("字数") }' in code
        assert 'SegmentedItem { text: qsTr("耗时") }' in code
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert 'SegmentedItem { text: qsTr("正确率") }' in code
        assert 'SegmentedItem { text: qsTr("速度") }' in code
        assert 'SegmentedItem { text: qsTr("场次") }' in code
        assert 'SegmentedItem { text: qsTr("最高速度") }' in code
        assert 'SegmentedItem { text: qsTr("键准") }' in code
        assert 'SegmentedItem { text: qsTr("峰值速度") }' in code
        assert 'SegmentedItem { text: qsTr("平均峰值速度") }' in code
        assert 'SegmentedItem { text: qsTr("平均正确率") }' in code
        assert 'SegmentedItem { text: qsTr("总击键数") }' in code
        assert 'SegmentedItem { text: qsTr("总修正次数") }' in code
        assert 'SegmentedItem { text: qsTr("总退格次数") }' in code
        assert 'SegmentedItem { text: qsTr("总标顶次数") }' in code
        assert 'SegmentedItem { text: qsTr("平均码长") }' in code
        assert 'SegmentedItem { text: qsTr("平均打词率") }' in code
        assert 'SegmentedItem { text: qsTr("峰值码长") }' in code
        assert 'SegmentedItem { text: qsTr("平均峰值码长") }' in code
        assert 'SegmentedItem { text: qsTr("峰值击键") }' in code
        assert 'SegmentedItem { text: qsTr("平均峰值击键") }' in code
        assert 'SegmentedItem { text: qsTr("平均击键") }' in code
        assert 'SegmentedItem { text: qsTr("平均有效速度") }' in code
        assert 'SegmentedItem { text: qsTr("峰值有效速度") }' in code
        assert 'SegmentedItem { text: qsTr("峰值正确率") }' in code
        assert 'SegmentedItem { text: qsTr("峰值打词率") }' in code
        assert 'SegmentedItem { text: qsTr("峰值键准") }' in code
        assert 'SegmentedItem { text: qsTr("平均错字") }' in code
        assert 'SegmentedItem { text: qsTr("峰值错字") }' in code
        assert 'SegmentedItem { text: qsTr("平均修正") }' in code
        assert 'SegmentedItem { text: qsTr("峰值修正") }' in code
        assert 'SegmentedItem { text: qsTr("平均退格") }' in code
        assert 'SegmentedItem { text: qsTr("峰值退格") }' in code
        assert 'SegmentedItem { text: qsTr("平均标顶") }' in code
        assert 'SegmentedItem { text: qsTr("峰值标顶") }' in code
        assert 'SegmentedItem { text: qsTr("平均耗时") }' in code
        assert 'SegmentedItem { text: qsTr("峰值耗时") }' in code
        assert 'SegmentedItem { text: qsTr("平均字数") }' in code
        assert 'SegmentedItem { text: qsTr("峰值字数") }' in code
        assert 'SegmentedItem { text: qsTr("平均正确字数") }' in code
        assert 'SegmentedItem { text: qsTr("峰值正确字数") }' in code
        assert 'SegmentedItem { text: qsTr("平均击键总数") }' in code
        assert 'SegmentedItem { text: qsTr("峰值击键总数") }' in code
        assert 'SegmentedItem { text: qsTr("总击键总数") }' in code
        assert 'SegmentedItem { text: qsTr("平均最慢字耗时") }' in code
        assert 'SegmentedItem { text: qsTr("平均最长连对") }' in code
        assert 'SegmentedItem { text: qsTr("平均最长连错") }' in code
        assert 'SegmentedItem { text: qsTr("峰值最长连对") }' in code
        # 指标切换是纯展示切换，不调桥接、不改范围。
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_peak_longest_correct_streak_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxPeakAccuracy" in code
        assert "Number(displayData[i].peakAccuracy)" in code
        assert "property real maxPeakWordTypingRate" in code
        assert "Number(displayData[i].peakWordTypingRate)" in code
        assert "property real maxPeakKeyAccuracy" in code
        assert "Number(displayData[i].peakKeyAccuracy)" in code
        assert "property real maxAvgErrorChars" in code
        assert "Number(displayData[i].avgErrorChars)" in code
        assert "property real maxPeakErrorChars" in code
        assert "Number(displayData[i].peakErrorChars)" in code
        assert "property real maxAvgCorrections" in code
        assert "Number(displayData[i].avgCorrections)" in code
        assert "property real maxPeakCorrections" in code
        assert "Number(displayData[i].peakCorrections)" in code
        assert "property real maxAvgBackspaces" in code
        assert "Number(displayData[i].avgBackspaces)" in code
        assert "property real maxPeakBackspaces" in code
        assert "Number(displayData[i].peakBackspaces)" in code
        assert "property real maxAvgBiaoDings" in code
        assert "Number(displayData[i].avgBiaoDings)" in code
        assert "property real maxPeakBiaoDings" in code
        assert "Number(displayData[i].peakBiaoDings)" in code
        assert "property real maxAvgTime" in code
        assert "Number(displayData[i].avgTime)" in code
        assert "property real maxPeakTime" in code
        assert "Number(displayData[i].peakTime)" in code
        assert "property real maxAvgChars" in code
        assert "property real maxPeakChars" in code
        assert "property real maxAvgCorrectChars" in code
        assert "property real maxPeakCorrectChars" in code
        assert "property real maxAvgKeyStrokeCount" in code
        assert "property real maxPeakKeyStrokeCount" in code
        assert "property real maxTotalKeyStrokeCount" in code
        assert "property real maxAvgSlowestCharTime" in code
        assert "property real maxAvgLongestCorrectStreak" in code
        assert "property real maxAvgLongestWrongStreak" in code
        assert "property real maxPeakLongestCorrectStreak" in code
        assert "Number(displayData[i].avgChars)" in code
        assert "Number(displayData[i].avgCorrectChars)" in code
        assert "Number(displayData[i].peakCorrectChars)" in code
        assert "Number(displayData[i].avgKeyStrokeCount)" in code
        assert "Number(displayData[i].peakKeyStrokeCount)" in code
        assert "Number(displayData[i].totalKeyStrokeCount)" in code
        assert "Number(displayData[i].avgSlowestCharTime)" in code
        assert "Number(displayData[i].avgLongestCorrectStreak)" in code
        assert "Number(displayData[i].avgLongestWrongStreak)" in code
        assert "Number(displayData[i].peakLongestCorrectStreak)" in code
        assert "property real axisMax: metricIndex === 0" in code
        # 峰值耗时轴上限走自己的 max(5, ceil(max × 1.15))，
        # 与峰值标顶同款轴底 5、计数峰值量纲，无 100 封顶。
        assert "Math.max(5, Math.ceil(maxPeakTime * 1.15))" in code
        # 平均峰值击键自 ADR-311 起为 metricIndex === 21 显式分支、轴底 10；
        # 平均击键自 ADR-315 起为 metricIndex === 22 显式分支、轴底 10；
        # 平均有效速度自 ADR-317 起为 metricIndex === 23 显式分支、轴底 10；
        # 峰值有效速度自 ADR-319 起为 metricIndex === 24 显式分支、轴底 10；
        # 峰值正确率自 ADR-321 起为 metricIndex === 25 显式分支、轴封顶 100；
        # 峰值打词率自 ADR-323 起为 metricIndex === 26 显式分支、轴封顶 100；
        # 峰值键准自 ADR-325 起为 metricIndex === 27 显式分支、轴封顶 100；
        # 平均错字自 ADR-327 起为 metricIndex === 28 显式分支、轴底 5；
        # 峰值错字自 ADR-329 起为 metricIndex === 29 显式分支、轴底 5；
        # 平均修正自 ADR-331 起为 metricIndex === 30 显式分支、轴底 5；
        # 峰值修正自 ADR-333 起为 metricIndex === 31 显式分支、轴底 5；
        # 平均退格自 ADR-335 起为 metricIndex === 32 显式分支、轴底 5；
        # 峰值退格自 ADR-337 起为 metricIndex === 33 显式分支、轴底 5；
        # 平均标顶自 ADR-339 起为 metricIndex === 34 显式分支、轴底 5；
        # 峰值标顶自 ADR-341 起为 metricIndex === 35 显式分支、轴底 5；
        # 平均耗时自 ADR-343 起为 metricIndex === 36 显式分支、轴底 5；
        # 峰值耗时自 ADR-345 起为 metricIndex === 37 显式分支、轴底 5；
        # 平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、峰值击键总数为 metricIndex === 43 显式分支、总击键总数为 metricIndex === 44 显式分支、平均最慢字耗时为 metricIndex === 45 显式分支、平均最长连对为 metricIndex === 46 显式分支、平均最长连错为 metricIndex === 47 显式分支、末位 else 为峰值最长连对，不另设 metricIndex === 48。
        assert (
            "                : metricIndex === 19\n"
            "                ? Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))\n"
            "                : metricIndex === 20\n"
            "                ? Math.max(10, Math.ceil(maxPeakKeyStroke * 1.15))\n"
            "                : metricIndex === 21\n"
            "                ? Math.max(10, Math.ceil(maxAvgPeakKeyStroke * 1.15))\n"
            "                : metricIndex === 22\n"
            "                ? Math.max(10, Math.ceil(maxAvgKeyStroke * 1.15))\n"
            "                : metricIndex === 23\n"
            "                ? Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))\n"
            "                : metricIndex === 24\n"
            "                ? Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))\n"
            "                : metricIndex === 25\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakAccuracy * 1.15)))\n"
            "                : metricIndex === 26\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakWordTypingRate * 1.15)))\n"
            "                : metricIndex === 27\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))\n"
            "                : metricIndex === 28\n"
            "                ? Math.max(5, Math.ceil(maxAvgErrorChars * 1.15))\n"
            "                : metricIndex === 29\n"
            "                ? Math.max(5, Math.ceil(maxPeakErrorChars * 1.15))\n"
            "                : metricIndex === 30\n"
            "                ? Math.max(5, Math.ceil(maxAvgCorrections * 1.15))\n"
            "                : metricIndex === 31\n"
            "                ? Math.max(5, Math.ceil(maxPeakCorrections * 1.15))\n"
            "                : metricIndex === 32\n"
            "                ? Math.max(5, Math.ceil(maxAvgBackspaces * 1.15))\n"
            "                : metricIndex === 33\n"
            "                ? Math.max(5, Math.ceil(maxPeakBackspaces * 1.15))\n"
            "                : metricIndex === 34\n"
            "                ? Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))\n"
            "                : metricIndex === 35\n"
            "                ? Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))\n"
            "                : metricIndex === 36\n"
            "                ? Math.max(5, Math.ceil(maxAvgTime * 1.15))\n"
            "                : metricIndex === 37\n"
            "                ? Math.max(5, Math.ceil(maxPeakTime * 1.15))\n"
            "                : metricIndex === 38\n"
            "                ? Math.max(5, Math.ceil(maxAvgChars * 1.15))\n"
            "                : metricIndex === 39\n"
            "                ? Math.max(5, Math.ceil(maxPeakChars * 1.15))\n"
            "                : metricIndex === 40\n"
            "                ? Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))\n"
            "                : metricIndex === 41\n"
            "                ? Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))\n"
            "                : metricIndex === 42\n"
            "                ? Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 43\n"
            "                ? Math.max(5, Math.ceil(maxPeakKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 44\n"
            "                ? Math.max(5, Math.ceil(maxTotalKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 45\n"
            "                ? Math.max(5, Math.ceil(maxAvgSlowestCharTime * 1.15))\n"
            "                : metricIndex === 46\n"
            "                ? Math.max(5, Math.ceil(maxAvgLongestCorrectStreak * 1.15))\n"
            "                : metricIndex === 47\n"
            "                ? Math.max(5, Math.ceil(maxAvgLongestWrongStreak * 1.15))\n"
            "                : Math.max(5, Math.ceil(maxPeakLongestCorrectStreak * 1.15))"
            in code
        )
        # 平均码长仍为 metricIndex === 16 显式分支、轴底 5；
        # 总标顶次数仍为 metricIndex === 15 显式分支、轴底 5；
        # 总退格次数仍为 metricIndex === 14 显式分支、轴底 5；
        # 总修正次数仍为 metricIndex === 13 显式分支、轴底 5；
        # 总击键数仍为 metricIndex === 12 显式分支、轴底 5；
        # 平均正确率仍为 metricIndex === 11 显式分支、轴封顶 100。
        assert (
            "                : metricIndex === 16\n"
            "                ? Math.max(5, Math.ceil(maxAvgCodeLength * 1.15))" in code
        )
        assert (
            "                : metricIndex === 15\n"
            "                ? Math.max(5, Math.ceil(maxBiaoDings * 1.15))" in code
        )
        assert (
            "                : metricIndex === 14\n"
            "                ? Math.max(5, Math.ceil(maxBackspaces * 1.15))" in code
        )
        assert (
            "                : metricIndex === 13\n"
            "                ? Math.max(5, Math.ceil(maxCorrections * 1.15))" in code
        )
        assert (
            "                : metricIndex === 12\n"
            "                ? Math.max(5, Math.ceil(maxKeyStrokes * 1.15))" in code
        )
        assert (
            "                : metricIndex === 11\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxAvgAccuracy * 1.15)))"
            in code
        )
        # 平均击键总数刻度为一位小数 "%.1f"：metricIndex === 42 走 "%.1f" 分支；
        # 平均最慢字耗时仍为 metricIndex === 45 走一位小数 "%.1f"；
        # 平均最长连对仍为 metricIndex === 46 走一位小数 "%.1f"；
        # 平均最长连错仍为 metricIndex === 47 走一位小数 "%.1f"；
        # 峰值最长连对刻度为一位小数 "%.1f"：metricIndex === 48 走 "%.1f" 分支；
        # 峰值正确字数仍为 metricIndex === 41 走一位小数 "%.1f"；
        # 平均正确字数仍为 metricIndex === 40 走一位小数 "%.1f"；
        # 峰值字数仍为 metricIndex === 39 走一位小数 "%.1f"；
        # 平均字数仍为 metricIndex === 38 走一位小数 "%.1f"；
        # 峰值耗时仍为 metricIndex === 37 走一位小数 "%.1f"；
        # 平均耗时仍为 metricIndex === 36 走一位小数 "%.1f"；
        # 峰值标顶仍为 metricIndex === 35 走一位小数 "%.1f"；
        # 平均标顶仍为 metricIndex === 34 走一位小数 "%.1f"；
        # 峰值退格仍为 metricIndex === 33 走一位小数 "%.1f"；
        # 平均退格仍为 metricIndex === 32 走一位小数 "%.1f"；
        # 峰值修正仍为 metricIndex === 31 走一位小数 "%.1f"；
        # 平均修正仍为 metricIndex === 30 走一位小数 "%.1f"；
        # 峰值错字仍为 metricIndex === 29 走一位小数 "%.1f"；
        # 平均错字仍为 metricIndex === 28 走一位小数 "%.1f"；
        # 峰值键准仍为 metricIndex === 27 走一位小数 "%.1f"；
        # 峰值打词率仍为 metricIndex === 26 走一位小数 "%.1f"；
        # 峰值正确率仍为 metricIndex === 25 走一位小数 "%.1f"；
        # 峰值有效速度仍为 metricIndex === 24 走一位小数 "%.1f"；平均有效速度仍为 metricIndex === 23 走一位小数 "%.1f"；平均击键仍为 metricIndex === 22 走一位小数 "%.1f"；平均峰值击键仍为 metricIndex === 21 走一位小数 "%.1f"；峰值击键仍为
        # metricIndex === 20 走一位小数 "%.1f"；平均峰值码长仍为
        # metricIndex === 19 走两位小数 "%.2f"；峰值码长仍为
        # metricIndex === 18 走两位小数 "%.2f"；平均码长仍为
        # metricIndex === 16 走两位小数 "%.2f"；平均打词率仍为
        # metricIndex === 17 走一位小数 "%.1f"，计数指标仍为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code
        # 柱标签：总修正次数为 metricIndex === 13 显式分支、总退格次数为
        # metricIndex === 14 显式分支、总标顶次数为 metricIndex === 15 显式分支、
        # 平均码长为 metricIndex === 16 显式分支、平均打词率为 metricIndex === 17 显式分支、
        # 峰值码长为 metricIndex === 18 显式分支、平均峰值码长为 metricIndex === 19 显式分支、
        # 峰值击键为 metricIndex === 20 显式分支、平均峰值击键为 metricIndex === 21 显式分支、平均击键为 metricIndex === 22 显式分支、平均有效速度为 metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为 metricIndex === 26 显式分支、峰值键准为 metricIndex === 27 显式分支、平均错字为 metricIndex === 28 显式分支、峰值错字为 metricIndex === 29 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、峰值击键总数为 metricIndex === 43 显式分支、总击键总数为 metricIndex === 44 显式分支、平均最慢字耗时为 metricIndex === 45 显式分支、平均最长连对为 metricIndex === 46 显式分支、平均最长连错为 metricIndex === 47 显式分支、末位 else 为峰值最长连对；总击键数仍为 metricIndex === 12 显式分支。
        assert (
            "                            : trendChart.metricIndex === 12\n"
            '                            ? qsTr("总击键数")\n'
            "                            : trendChart.metricIndex === 13\n"
            '                            ? qsTr("总修正次数")\n'
            "                            : trendChart.metricIndex === 14\n"
            '                            ? qsTr("总退格次数")\n'
            "                            : trendChart.metricIndex === 15\n"
            '                            ? qsTr("总标顶次数")\n'
            "                            : trendChart.metricIndex === 16\n"
            '                            ? qsTr("平均码长")\n'
            "                            : trendChart.metricIndex === 17\n"
            '                            ? qsTr("平均打词率")\n'
            "                            : trendChart.metricIndex === 18\n"
            '                            ? qsTr("峰值码长")\n'
            "                            : trendChart.metricIndex === 19\n"
            '                            ? qsTr("平均峰值码长")\n'
            "                            : trendChart.metricIndex === 20\n"
            '                            ? qsTr("峰值击键")\n'
            "                            : trendChart.metricIndex === 21\n"
            '                            ? qsTr("平均峰值击键")\n'
            "                            : trendChart.metricIndex === 22\n"
            '                            ? qsTr("平均击键")\n'
            "                            : trendChart.metricIndex === 23\n"
            '                            ? qsTr("平均有效速度")\n'
            "                            : trendChart.metricIndex === 24\n"
            '                            ? qsTr("峰值有效速度")\n'
            "                            : trendChart.metricIndex === 25\n"
            '                            ? qsTr("峰值正确率")\n'
            "                            : trendChart.metricIndex === 26\n"
            '                            ? qsTr("峰值打词率")\n'
            "                            : trendChart.metricIndex === 27\n"
            '                            ? qsTr("峰值键准")\n'
            "                            : trendChart.metricIndex === 28\n"
            '                            ? qsTr("平均错字")\n'
            "                            : trendChart.metricIndex === 29\n"
            '                            ? qsTr("峰值错字")\n'
            "                            : trendChart.metricIndex === 30\n"
            '                            ? qsTr("平均修正")\n'
            "                            : trendChart.metricIndex === 31\n"
            '                            ? qsTr("峰值修正")\n'
            "                            : trendChart.metricIndex === 32\n"
            '                            ? qsTr("平均退格")\n'
            "                            : trendChart.metricIndex === 33\n"
            '                            ? qsTr("峰值退格")\n'
            "                            : trendChart.metricIndex === 34\n"
            '                            ? qsTr("平均标顶")\n'
            "                            : trendChart.metricIndex === 35\n"
            '                            ? qsTr("峰值标顶")\n'
            "                            : trendChart.metricIndex === 36\n"
            '                            ? qsTr("平均耗时")\n'
            "                            : trendChart.metricIndex === 37\n"
            '                            ? qsTr("峰值耗时")\n'
            "                            : trendChart.metricIndex === 38\n"
            '                            ? qsTr("平均字数")\n'
            "                            : trendChart.metricIndex === 39\n"
            '                            ? qsTr("峰值字数")\n'
            "                            : trendChart.metricIndex === 40\n"
            '                            ? qsTr("平均正确字数")\n'
            "                            : trendChart.metricIndex === 41\n"
            '                            ? qsTr("峰值正确字数")\n'
            "                            : trendChart.metricIndex === 42\n"
            '                            ? qsTr("平均击键总数")\n'
            "                            : trendChart.metricIndex === 43\n"
            '                            ? qsTr("峰值击键总数")\n'
            "                            : trendChart.metricIndex === 44\n"
            '                            ? qsTr("总击键总数")\n'
            "                            : trendChart.metricIndex === 45\n"
            '                            ? qsTr("平均最慢字耗时")\n'
            "                            : trendChart.metricIndex === 46\n"
            '                            ? qsTr("平均最长连对")\n'
            "                            : trendChart.metricIndex === 47\n"
            '                            ? qsTr("平均最长连错")\n'
            '                            : qsTr("峰值最长连对")' in code
        )
        # 绘图值：总修正次数为 metricIndex === 13 显式分支、总退格次数为
        # metricIndex === 14 显式分支、总标顶次数为 metricIndex === 15 显式分支、
        # 平均码长为 metricIndex === 16 显式分支、平均打词率为 metricIndex === 17 显式分支、
        # 峰值码长为 metricIndex === 18 显式分支、平均峰值码长为 metricIndex === 19 显式分支、
        # 峰值击键为 metricIndex === 20 显式分支、平均峰值击键为 metricIndex === 21 显式分支、平均击键为 metricIndex === 22 显式分支、平均有效速度为 metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为 metricIndex === 26 显式分支、峰值键准为 metricIndex === 27 显式分支、平均错字为 metricIndex === 28 显式分支、峰值错字为 metricIndex === 29 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、峰值击键总数为 metricIndex === 43 显式分支、总击键总数为 metricIndex === 44 显式分支、平均最慢字耗时为 metricIndex === 45 显式分支、平均最长连对为 metricIndex === 46 显式分支、平均最长连错为 metricIndex === 47 显式分支、末位 else 读逐周期 peakLongestCorrectStreak 原值，缺失以 0 兜底。
        assert "else if (metricIndex === 13)" in code
        assert "else if (metricIndex === 14)" in code
        assert "else if (metricIndex === 15)" in code
        assert "else if (metricIndex === 16)" in code
        assert "else if (metricIndex === 17)" in code
        assert "else if (metricIndex === 18)" in code
        assert "else if (metricIndex === 19)" in code
        assert "else if (metricIndex === 20)" in code
        assert "else if (metricIndex === 21)" in code
        assert "else if (metricIndex === 22)" in code
        assert "else if (metricIndex === 23)" in code
        assert "else if (metricIndex === 24)" in code
        assert "else if (metricIndex === 25)" in code
        assert "else if (metricIndex === 26)" in code
        assert "else if (metricIndex === 27)" in code
        assert "else if (metricIndex === 28)" in code
        assert "else if (metricIndex === 29)" in code
        assert "else if (metricIndex === 30)" in code
        assert "else if (metricIndex === 31)" in code
        assert "else if (metricIndex === 32)" in code
        assert "else if (metricIndex === 33)" in code
        assert "else if (metricIndex === 34)" in code
        assert "else if (metricIndex === 35)" in code
        assert "else if (metricIndex === 36)" in code
        assert "else if (metricIndex === 37)" in code
        assert "else if (metricIndex === 38)" in code
        assert "else if (metricIndex === 39)" in code
        assert "else if (metricIndex === 40)" in code
        assert "else if (metricIndex === 41)" in code
        assert "else if (metricIndex === 42)" in code
        assert "else if (metricIndex === 43)" in code
        assert "else if (metricIndex === 44)" in code
        assert "else if (metricIndex === 45)" in code
        assert "else if (metricIndex === 46)" in code
        assert "else if (metricIndex === 47)" in code
        assert "else if (metricIndex === 29)" in code
        assert (
            "values.push(item && item.corrections ? Number(item.corrections) : 0)"
            in code
        )
        assert (
            "values.push(item && item.backspaces ? Number(item.backspaces) : 0)" in code
        )
        assert (
            "values.push(item && item.biaoDings ? Number(item.biaoDings) : 0)" in code
        )
        assert (
            "values.push(item && item.avgCodeLength ? Number(item.avgCodeLength) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgWordTypingRate ? Number(item.avgWordTypingRate) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakKeyStroke ? Number(item.peakKeyStroke) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgPeakKeyStroke ? Number(item.avgPeakKeyStroke) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgKeyStroke ? Number(item.avgKeyStroke) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakEffectiveSpeed ? Number(item.peakEffectiveSpeed) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
            in code
        )
        assert "values.push(item && item.avgTime ? Number(item.avgTime) : 0)" in code
        assert "values.push(item && item.peakTime ? Number(item.peakTime) : 0)" in code
        assert "values.push(item && item.avgChars ? Number(item.avgChars) : 0)" in code
        assert (
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)" in code
        )
        assert (
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakLongestCorrectStreak ? Number(item.peakLongestCorrectStreak) : 0)"
            in code
        )
        assert code.index(
            "values.push(item && item.corrections ? Number(item.corrections) : 0)"
        ) < code.index(
            "values.push(item && item.backspaces ? Number(item.backspaces) : 0)"
        )
        assert code.index(
            "values.push(item && item.backspaces ? Number(item.backspaces) : 0)"
        ) < code.index(
            "values.push(item && item.biaoDings ? Number(item.biaoDings) : 0)"
        )
        assert code.index(
            "values.push(item && item.biaoDings ? Number(item.biaoDings) : 0)"
        ) < code.index(
            "values.push(item && item.avgCodeLength ? Number(item.avgCodeLength) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgCodeLength ? Number(item.avgCodeLength) : 0)"
        ) < code.index(
            "values.push(item && item.avgWordTypingRate ? Number(item.avgWordTypingRate) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgWordTypingRate ? Number(item.avgWordTypingRate) : 0)"
        ) < code.index(
            "values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)"
        ) < code.index(
            "values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)"
        ) < code.index(
            "values.push(item && item.peakKeyStroke ? Number(item.peakKeyStroke) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakKeyStroke ? Number(item.peakKeyStroke) : 0)"
        ) < code.index(
            "values.push(item && item.avgPeakKeyStroke ? Number(item.avgPeakKeyStroke) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgPeakKeyStroke ? Number(item.avgPeakKeyStroke) : 0)"
        ) < code.index(
            "values.push(item && item.avgKeyStroke ? Number(item.avgKeyStroke) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgKeyStroke ? Number(item.avgKeyStroke) : 0)"
        ) < code.index(
            "values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)"
        ) < code.index(
            "values.push(item && item.peakEffectiveSpeed ? Number(item.peakEffectiveSpeed) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakEffectiveSpeed ? Number(item.peakEffectiveSpeed) : 0)"
        ) < code.index(
            "values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)"
        ) < code.index(
            "values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)"
        ) < code.index(
            "values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)"
        ) < code.index(
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
        ) < code.index(
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
        ) < code.index(
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
        ) < code.index(
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
        ) < code.index(
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
        ) < code.index(
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
        ) < code.index("values.push(item && item.avgTime ? Number(item.avgTime) : 0)")
        assert code.index(
            "values.push(item && item.avgTime ? Number(item.avgTime) : 0)"
        ) < code.index("values.push(item && item.peakTime ? Number(item.peakTime) : 0)")
        assert code.index(
            "values.push(item && item.peakTime ? Number(item.peakTime) : 0)"
        ) < code.index("values.push(item && item.avgChars ? Number(item.avgChars) : 0)")
        assert code.index(
            "values.push(item && item.avgChars ? Number(item.avgChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
        ) < code.index(
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
        ) < code.index(
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
        ) < code.index(
            "values.push(item && item.peakLongestCorrectStreak ? Number(item.peakLongestCorrectStreak) : 0)"
        )
        # 平均击键总数系列用主色（计数均值量纲，不另设专色），错误字仍用警示色，
        # 正确字仍用成功色。
        assert "systemSuccessColor" in code
        assert "systemCriticalColor" in code

    def test_other_forty_eight_branches_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxChars" in code
        assert "Math.ceil(maxChars * 1.15)" in code
        assert "property real maxTimeSeconds" in code
        assert "Math.ceil(maxTimeSeconds * 1.15)" in code
        assert "property real maxErrorChars" in code
        assert "Math.max(5, Math.ceil(maxErrorChars * 1.15))" in code
        assert "property real maxCorrectChars" in code
        assert "Math.max(5, Math.ceil(maxCorrectChars * 1.15))" in code
        assert "property real maxAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAccuracy * 1.15)))" in code
        assert "property real maxSpeed" in code
        assert "Math.max(10, Math.ceil(maxSpeed * 1.15))" in code
        assert "property real maxSessions" in code
        assert "Math.max(5, Math.ceil(maxSessions * 1.15))" in code
        assert "property real maxMaxSpeed" in code
        assert "Math.max(10, Math.ceil(maxMaxSpeed * 1.15))" in code
        assert "property real maxKeyAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxKeyAccuracy * 1.15)))" in code
        assert "property real maxPeakSpeed" in code
        assert "Math.max(10, Math.ceil(maxPeakSpeed * 1.15))" in code
        assert "property real maxAvgPeakSpeed" in code
        assert "Math.max(10, Math.ceil(maxAvgPeakSpeed * 1.15))" in code
        assert "property real maxAvgAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAvgAccuracy * 1.15)))" in code
        assert "property real maxKeyStrokes" in code
        assert "Math.max(5, Math.ceil(maxKeyStrokes * 1.15))" in code
        assert "property real maxCorrections" in code
        assert "Math.max(5, Math.ceil(maxCorrections * 1.15))" in code
        assert "property real maxBackspaces" in code
        assert "Math.max(5, Math.ceil(maxBackspaces * 1.15))" in code
        assert "property real maxBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxBiaoDings * 1.15))" in code
        assert "property real maxAvgCodeLength" in code
        assert "Math.max(5, Math.ceil(maxAvgCodeLength * 1.15))" in code
        assert "property real maxAvgWordTypingRate" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxAvgWordTypingRate * 1.15)))" in code
        )
        assert "property real maxPeakCodeLength" in code
        assert "Math.max(5, Math.ceil(maxPeakCodeLength * 1.15))" in code
        assert "property real maxAvgPeakCodeLength" in code
        assert "Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))" in code
        assert "property real maxPeakKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxPeakKeyStroke * 1.15))" in code
        assert "property real maxAvgPeakKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxAvgPeakKeyStroke * 1.15))" in code
        assert "property real maxAvgKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxAvgKeyStroke * 1.15))" in code
        assert "property real maxAvgEffectiveSpeed" in code
        assert "Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))" in code
        assert "property real maxPeakEffectiveSpeed" in code
        assert "Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))" in code
        assert "property real maxPeakAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxPeakAccuracy * 1.15)))" in code
        assert "property real maxPeakWordTypingRate" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxPeakWordTypingRate * 1.15)))"
            in code
        )
        assert "property real maxPeakKeyAccuracy" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))" in code
        )
        assert "property real maxAvgErrorChars" in code
        assert "Math.max(5, Math.ceil(maxAvgErrorChars * 1.15))" in code
        assert "property real maxPeakErrorChars" in code
        assert "Math.max(5, Math.ceil(maxPeakErrorChars * 1.15))" in code
        assert "property real maxAvgCorrections" in code
        assert "Math.max(5, Math.ceil(maxAvgCorrections * 1.15))" in code
        assert "property real maxPeakCorrections" in code
        assert "Math.max(5, Math.ceil(maxPeakCorrections * 1.15))" in code
        assert "property real maxAvgBackspaces" in code
        assert "Math.max(5, Math.ceil(maxAvgBackspaces * 1.15))" in code
        assert "property real maxPeakBackspaces" in code
        assert "Math.max(5, Math.ceil(maxPeakBackspaces * 1.15))" in code
        assert "property real maxAvgBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))" in code
        assert "property real maxPeakBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))" in code
        assert "property real maxAvgTime" in code
        assert "Math.max(5, Math.ceil(maxAvgTime * 1.15))" in code
        assert "property real maxPeakTime" in code
        assert "Math.max(5, Math.ceil(maxPeakTime * 1.15))" in code
        assert "property real maxAvgChars" in code
        assert "property real maxPeakChars" in code
        assert "property real maxAvgCorrectChars" in code
        assert "property real maxPeakCorrectChars" in code
        assert "property real maxAvgKeyStrokeCount" in code
        assert "property real maxPeakKeyStrokeCount" in code
        assert "property real maxTotalKeyStrokeCount" in code
        assert "Math.max(5, Math.ceil(maxAvgChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakKeyStrokeCount * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxTotalKeyStrokeCount * 1.15))" in code
        assert "property real maxAvgSlowestCharTime" in code
        assert "Math.max(5, Math.ceil(maxAvgSlowestCharTime * 1.15))" in code
        assert "property real maxAvgLongestCorrectStreak" in code
        assert "Math.max(5, Math.ceil(maxAvgLongestCorrectStreak * 1.15))" in code
        assert "property real maxAvgLongestWrongStreak" in code
        assert "Math.max(5, Math.ceil(maxAvgLongestWrongStreak * 1.15))" in code
        assert "property real maxPeakLongestCorrectStreak" in code
        assert "Math.max(5, Math.ceil(maxPeakLongestCorrectStreak * 1.15))" in code
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "暂无趋势数据" in code

    def test_trend_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _code(_read(TREND))
        assert "property var typingHistoryDailyTrend: []" in code
        assert "appBridge.typingHistoryDailyTrend" not in code
        assert (
            "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend"
            in _code(_read(PAGE))
        )
        bridge = _read(BRIDGE)
        assert "def typingHistoryDailyTrend" in bridge
        assert "period = self._trend_period" in bridge
        assert "get_trend(period)" in bridge

    def test_architecture_mentions_phase133(self) -> None:
        arch = _read(ARCH)
        assert "Phase 133-part1" in arch
        assert "ADR-413" in arch
