from datetime import date

from src.backend.application.gateways.typing_history_gateway import TypingHistoryGateway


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


def _record(date_text: str, chars: int, time_seconds=None, wrong=None):
    record = {"date": date_text, "charNum": chars}
    if time_seconds is not None:
        record["time"] = time_seconds
    if wrong is not None:
        record["wrongNum"] = wrong
    return record


def test_hourly_trend_aggregates_recent_24_hours_by_hour():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:15:00", 20),
                _record("2026-07-09 10:55:00", 5),
                _record("2026-07-09T23:00:00", 7),
                _record("2026-07-08 10:00:00", 99),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("hour")

    assert len(trend) == 24
    assert trend[10] == {
        "date": "2026-07-09 10:00",
        "period": "hour",
        "chars": 25,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 25,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 2,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 12.5,
        "peakChars": 20.0,
        "avgCorrectChars": 12.5,
        "peakCorrectChars": 20.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }
    assert trend[23] == {
        "date": "2026-07-09 23:00",
        "period": "hour",
        "chars": 7,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 7,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 7.0,
        "peakChars": 7.0,
        "avgCorrectChars": 7.0,
        "peakCorrectChars": 7.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }


def test_daily_trend_keeps_recent_30_days_by_day():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-08 10:00:00", 20),
                _record("2026-07-09 10:00:00", 7),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert len(trend) == 30
    assert trend[-2] == {
        "date": "2026-07-08",
        "period": "day",
        "chars": 20,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 20,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 20.0,
        "peakChars": 20.0,
        "avgCorrectChars": 20.0,
        "peakCorrectChars": 20.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }
    assert trend[-1] == {
        "date": "2026-07-09",
        "period": "day",
        "chars": 7,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 7,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 7.0,
        "peakChars": 7.0,
        "avgCorrectChars": 7.0,
        "peakCorrectChars": 7.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }


def test_weekly_trend_aggregates_recent_12_iso_weeks():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-06 10:00:00", 20),
                _record("2026-07-09 10:00:00", 7),
                _record("2026-06-29 09:00:00", 3),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("week")

    assert len(trend) == 12
    assert trend[-2] == {
        "date": "2026-W27",
        "period": "week",
        "chars": 3,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 3,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 3.0,
        "peakChars": 3.0,
        "avgCorrectChars": 3.0,
        "peakCorrectChars": 3.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }
    assert trend[-1] == {
        "date": "2026-W28",
        "period": "week",
        "chars": 27,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 27,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 2,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 13.5,
        "peakChars": 20.0,
        "avgCorrectChars": 13.5,
        "peakCorrectChars": 20.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }


def test_monthly_trend_aggregates_recent_12_months():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:00:00", 20),
                _record("2026-07-01 10:00:00", 7),
                _record("2026-06-30 09:00:00", 3),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("month")

    assert len(trend) == 12
    assert trend[-2] == {
        "date": "2026-06",
        "period": "month",
        "chars": 3,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 3,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 3.0,
        "peakChars": 3.0,
        "avgCorrectChars": 3.0,
        "peakCorrectChars": 3.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }
    assert trend[-1] == {
        "date": "2026-07",
        "period": "month",
        "chars": 27,
        "timeSeconds": 0.0,
        "errorChars": 0,
        "correctChars": 27,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 2,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 0.0,
        "peakTime": 0.0,
        "avgChars": 13.5,
        "peakChars": 20.0,
        "avgCorrectChars": 13.5,
        "peakCorrectChars": 20.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }


# Phase 52-part1：趋势四粒度逐周期 timeSeconds——单场 time 原值加总、
# 1 位小数，不由字数或平均速度反推；缺失 / 非法 / 负值不计入。
def test_daily_trend_sums_time_seconds_per_day():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-08 10:00:00", 20, 300.0),
                _record("2026-07-08 11:00:00", 5, 125.55),
                _record("2026-07-09 10:00:00", 7, 1800.0),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert len(trend) == 30
    assert trend[-2] == {
        "date": "2026-07-08",
        "period": "day",
        "chars": 25,
        "timeSeconds": 425.6,
        "errorChars": 0,
        "correctChars": 25,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 2,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 212.8,
        "peakTime": 300.0,
        "avgChars": 12.5,
        "peakChars": 20.0,
        "avgCorrectChars": 12.5,
        "peakCorrectChars": 20.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }
    assert trend[-1] == {
        "date": "2026-07-09",
        "period": "day",
        "chars": 7,
        "timeSeconds": 1800.0,
        "errorChars": 0,
        "correctChars": 7,
        "accuracy": 100.0,
        "speed": 0.0,
        "maxSpeed": 0.0,
        "sessions": 1,
        "keyAccuracy": 0.0,
        "peakSpeed": 0.0,
        "avgPeakSpeed": 0.0,
        "avgAccuracy": 100.0,
        "keyStrokes": 0,
        "corrections": 0,
        "avgCorrections": 0.0,
        "peakCorrections": 0.0,
        "backspaces": 0,
        "avgBackspaces": 0.0,
        "peakBackspaces": 0.0,
        "biaoDings": 0,
        "avgBiaoDings": 0.0,
        "peakBiaoDings": 0.0,
        "avgTime": 1800.0,
        "peakTime": 1800.0,
        "avgChars": 7.0,
        "peakChars": 7.0,
        "avgCorrectChars": 7.0,
        "peakCorrectChars": 7.0,
        "avgKeyStrokeCount": 0.0,
        "peakKeyStrokeCount": 0.0,
        "totalKeyStrokeCount": 0.0,
        "avgSlowestCharTime": 0.0,
        "avgLongestCorrectStreak": 0.0,
        "avgLongestWrongStreak": 0.0,
        "peakLongestCorrectStreak": 0.0,
        "avgCodeLength": 0.0,
        "avgWordTypingRate": 0.0,
        "peakCodeLength": 0.0,
        "avgPeakCodeLength": 0.0,
        "peakKeyStroke": 0.0,
        "avgPeakKeyStroke": 0.0,
        "avgKeyStroke": 0.0,
        "avgEffectiveSpeed": 0.0,
        "peakEffectiveSpeed": 0.0,
        "peakAccuracy": 100.0,
        "peakWordTypingRate": 0.0,
        "peakKeyAccuracy": 0.0,
        "avgErrorChars": 0.0,
        "peakErrorChars": 0.0,
    }


def test_trend_time_ignores_missing_invalid_negative():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:00:00", 10, 60.0),
                _record("2026-07-09 11:00:00", 10),  # 缺失 time
                _record("2026-07-09 12:00:00", 10, "bad"),  # 非法 time
                _record("2026-07-09 13:00:00", 10, -5.0),  # 负值 time
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert trend[-1]["chars"] == 40
    assert trend[-1]["timeSeconds"] == 60.0


def test_trend_same_chars_different_time_differs():
    # 鉴别例：两天字数相同、耗时一短一长，timeSeconds 不再同高。
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-08 10:00:00", 100, 300.0),
                _record("2026-07-09 10:00:00", 100, 1800.0),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert trend[-2]["chars"] == trend[-1]["chars"] == 100
    assert trend[-2]["timeSeconds"] == 300.0
    assert trend[-1]["timeSeconds"] == 1800.0


def test_hourly_weekly_monthly_trends_carry_time_seconds():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:15:00", 20, 100.0),
                _record("2026-07-09 10:55:00", 5, 50.0),
                _record("2026-07-06 10:00:00", 20, 200.0),
                _record("2026-06-30 09:00:00", 3, 30.0),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    hourly = gateway.get_trend("hour")
    assert hourly[10]["chars"] == 25
    assert hourly[10]["timeSeconds"] == 150.0

    weekly = gateway.get_trend("week")
    assert weekly[-1]["chars"] == 45
    assert weekly[-1]["timeSeconds"] == 350.0

    monthly = gateway.get_trend("month")
    assert monthly[-1]["chars"] == 45
    assert monthly[-1]["timeSeconds"] == 350.0
    assert monthly[-2]["chars"] == 3
    assert monthly[-2]["timeSeconds"] == 30.0


# Phase 53-part1：趋势四粒度逐周期 errorChars——各记录 wrongNum
# 原值相加（int，不由字数或平均速度反推；缺失 / 非法 / 负值
# 由 _safe_int 钳制为 0，不计入）。
def test_daily_trend_sums_error_chars_per_day():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-08 10:00:00", 20, 300.0, 3),
                _record("2026-07-08 11:00:00", 5, 125.55, 4),
                _record("2026-07-09 10:00:00", 7, 1800.0, 0),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert len(trend) == 30
    assert trend[-2]["errorChars"] == 7
    assert isinstance(trend[-2]["errorChars"], int)
    assert trend[-1]["errorChars"] == 0


def test_trend_error_chars_ignores_missing_invalid_negative():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:00:00", 10, 60.0, 2),
                _record("2026-07-09 11:00:00", 10, 60.0),  # 缺失 wrongNum
                _record("2026-07-09 12:00:00", 10, 60.0, "bad"),  # 非法
                _record("2026-07-09 13:00:00", 10, 60.0, -5),  # 负值
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert trend[-1]["chars"] == 40
    assert trend[-1]["errorChars"] == 2


def test_trend_same_chars_same_time_different_errors_differs():
    # 鉴别例：两天字数、耗时均相同，错误字数一少一多，
    # errorChars 不再同高。
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-08 10:00:00", 100, 300.0, 1),
                _record("2026-07-09 10:00:00", 100, 300.0, 25),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    trend = gateway.get_trend("day")

    assert trend[-2]["chars"] == trend[-1]["chars"] == 100
    assert trend[-2]["timeSeconds"] == trend[-1]["timeSeconds"] == 300.0
    assert trend[-2]["errorChars"] == 1
    assert trend[-1]["errorChars"] == 25


def test_hourly_weekly_monthly_trends_carry_error_chars():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:15:00", 20, 100.0, 2),
                _record("2026-07-09 10:55:00", 5, 50.0, 3),
                _record("2026-07-06 10:00:00", 20, 200.0, 4),
                _record("2026-06-30 09:00:00", 3, 30.0, 1),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )

    hourly = gateway.get_trend("hour")
    assert hourly[10]["chars"] == 25
    assert hourly[10]["errorChars"] == 5

    weekly = gateway.get_trend("week")
    assert weekly[-1]["chars"] == 45
    assert weekly[-1]["errorChars"] == 9

    monthly = gateway.get_trend("month")
    assert monthly[-1]["chars"] == 45
    assert monthly[-1]["errorChars"] == 9
    assert monthly[-2]["chars"] == 3
    assert monthly[-2]["errorChars"] == 1


def test_trend_zero_fills_carry_sessions_zero_when_no_history():
    """ADR-628：空历史时四路趋势仍返回定长零填列表，每桶 sessions 均为 0。

    这是 QML 侧 hasData 改为“区间内有场次”的数据契约：列表非空不等于
    有数据，空态是否出现只看 sessions。
    """
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore([]),
        today_provider=lambda: date(2026, 7, 9),
    )

    expected_lengths = {"hour": 24, "day": 30, "week": 12, "month": 12}
    for period, length in expected_lengths.items():
        trend = gateway.get_trend(period)
        assert len(trend) == length, period
        assert all("sessions" in bucket for bucket in trend), period
        assert all(bucket["sessions"] == 0 for bucket in trend), period


def test_trend_sessions_positive_only_in_buckets_with_records():
    """ADR-628：只有落入记录的桶 sessions > 0，其余桶仍为 0。

    sessions > 0 是 hasData 的唯一判据：单条今日记录只点亮当日桶，
    不应让整条定长列表被误判为有数据。
    """
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore([_record("2026-07-09 10:00:00", 7)]),
        today_provider=lambda: date(2026, 7, 9),
    )

    daily = gateway.get_trend("day")
    assert len(daily) == 30
    assert sum(1 for bucket in daily if bucket["sessions"] > 0) == 1
    assert daily[-1]["sessions"] == 1
    assert all(bucket["sessions"] == 0 for bucket in daily[:-1])

    hourly = gateway.get_trend("hour")
    assert len(hourly) == 24
    assert sum(1 for bucket in hourly if bucket["sessions"] > 0) == 1
    assert hourly[10]["sessions"] == 1
    assert all(bucket["sessions"] == 0 for i, bucket in enumerate(hourly) if i != 10)
