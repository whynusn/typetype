"""ADR-681：历史记录/totals 值域收口——读回不归一化不等于可信。

探针背景：_load_normalized 名为归一化却原样透传记录，元素级
毒化（非 dict 记录、10**400 计数、inf 速度、类型毒化字符串、
10 万条记录）让 summary/trend 每次访问都崩或溢出 inf，append
正常记录也修不好；totals 计数无上限、daily 垃圾键永驻。
"""

import json
import math
from datetime import date

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.application.gateways.typing_totals_gateway import (
    TypingTotalsGateway,
)
from src.backend.integration.json_typing_history_store import (
    JsonTypingHistoryStore,
)
from src.backend.integration.json_typing_totals_store import (
    JsonTypingTotalsStore,
)
from src.backend.utils.safe_numbers import (
    MAX_SAFE_COUNT,
    MAX_SAFE_METRIC,
    clamp_count,
    clamp_metric,
)


def _history_gateway(tmp_path, records):
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": 1, "records": records}), encoding="utf-8")
    return TypingHistoryGateway(JsonTypingHistoryStore(path)), path


def _totals_gateway(tmp_path, payload):
    path = tmp_path / "totals.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return (
        TypingTotalsGateway(
            JsonTypingTotalsStore(path),
            today_provider=lambda: date(2026, 12, 10),
        ),
        path,
    )


def test_clamp_count_and_metric_bounds():
    assert clamp_count(10**400) == MAX_SAFE_COUNT
    assert clamp_count(-5) == 0
    assert clamp_count(float("inf")) == 0
    assert clamp_count("bad") == 0
    assert clamp_metric(1e308) == MAX_SAFE_METRIC
    assert clamp_metric(-1e308) == -MAX_SAFE_METRIC
    assert clamp_metric(float("nan")) == 0.0
    # 负指标保留（ADR-379 显示侧兜底口径），只封顶绝对值。
    assert clamp_metric(-5.0) == -5.0


def test_non_dict_records_dropped_not_crash(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path, [123, "x", None, [1], {"speed": 60, "charNum": 10}]
    )
    assert gateway.get_count() == 1
    assert gateway.get_summary()["total_sessions"] == 1
    assert gateway.get_trend()


def test_huge_count_and_speed_clamped_in_summary_and_trend(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path,
        [
            {
                "charNum": 10**400,
                "wrongNum": 0,
                "speed": 1e308,
                "date": "2026-12-10 10:00:00",
            },
            {"speed": 1e308, "date": "2026-12-10 11:00:00"},
        ],
    )
    summary = gateway.get_summary()
    assert summary["total_chars"] == MAX_SAFE_COUNT
    assert summary["average_speed"] == MAX_SAFE_METRIC
    assert math.isfinite(summary["average_speed"])
    trend = gateway.get_trend()
    assert all(math.isfinite(row["speed"]) for row in trend)


def test_infinite_time_and_key_accuracy_do_not_poison(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path,
        [
            {
                "speed": 60,
                "time": float("inf"),
                "keyAccuracy": float("inf"),
                "date": "2026-12-10 10:00:00",
            }
        ],
    )
    summary = gateway.get_summary()
    assert summary["total_time_seconds"] == 0.0
    assert summary["average_key_accuracy"] == 0.0


def test_type_poisoned_strings_and_slow_chars_sanitized(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path,
        [
            {
                "speed": 60,
                "date": {"x": 1},
                "scoreText": ["x"],
                "segmentNo": 123,
                "sourceKey": "k" * 10000,
                "slowChars": "notalist",
            }
        ],
    )
    (record,) = gateway.get_records()
    assert record["date"] == ""  # 读回不伪造到今天
    assert record["scoreText"] == ""
    assert record["segmentNo"] == ""
    assert len(record["sourceKey"]) == 512
    assert record["slowChars"] == []


def test_slow_chars_entries_bounded(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path,
        [
            {
                "speed": 60,
                "slowChars": [["字", 1.5], ["坏"], [123, 1], ["词", 1e308]]
                + [["字", 0.1]] * 200,
            }
        ],
    )
    (record,) = gateway.get_records()
    assert record["slowChars"][:2] == [["字", 1.5], ["词", MAX_SAFE_METRIC]]
    assert len(record["slowChars"]) == 100


def test_unknown_scalar_fields_kept_nested_dropped(tmp_path):
    gateway, _ = _history_gateway(
        tmp_path,
        [{"speed": 60, "futureField": 42, "nested": {"a": 1}, "big": 10**400}],
    )
    (record,) = gateway.get_records()
    assert record["futureField"] == 42
    assert "nested" not in record
    assert record["big"] == MAX_SAFE_COUNT


def test_read_caps_record_count_and_negative_limit(tmp_path):
    gateway, _ = _history_gateway(tmp_path, [{"speed": 1}] * 50)
    gateway._max_records = 10
    assert gateway.get_count() == 10
    assert gateway.get_records(-1) == []
    assert len(gateway.get_records(999)) == 10


def test_append_sanitizes_and_file_self_heals(tmp_path):
    gateway, path = _history_gateway(tmp_path, [123, {"speed": 1e308}])
    gateway.append_record(
        {"speed": 2, "charNum": 10**400, "date": 12345, "scoreText": "\ud800x"}
    )
    saved = json.loads(path.read_text(encoding="utf-8"))["records"]
    assert all(isinstance(r, dict) for r in saved)
    assert saved[0]["charNum"] == MAX_SAFE_COUNT
    assert saved[0]["scoreText"] == "\ufffdx"
    assert saved[0]["date"]  # 新记录非法 date 填当前时间
    assert gateway.get_summary()["total_sessions"] == 2


def test_totals_huge_count_capped_and_garbage_daily_keys_pruned(tmp_path):
    gateway, path = _totals_gateway(
        tmp_path,
        {
            "total_chars": 10**400,
            "daily": {
                "2026-12-10": 10**400,
                "garbage": 5,
                "2026-W01-1": 5,
                "2026-02-30": 5,
            },
        },
    )
    assert gateway.total_chars == MAX_SAFE_COUNT
    assert gateway.today_chars == MAX_SAFE_COUNT
    gateway.record_session(5)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {
        "total_chars": MAX_SAFE_COUNT,
        "daily": {"2026-12-10": MAX_SAFE_COUNT},
    }


def test_totals_record_session_increment_capped(tmp_path):
    gateway, _ = _totals_gateway(tmp_path, {"total_chars": 0, "daily": {}})
    gateway.record_session(10**400)
    assert gateway.total_chars == MAX_SAFE_COUNT
    gateway.record_session(-5)
    assert gateway.total_chars == MAX_SAFE_COUNT


def test_loaded_missing_or_invalid_metric_stays_excluded_from_mean(tmp_path):
    # 净化保留缺失语义：填 0 会把缺失/非法场次算进均值分母。
    gateway, _ = _history_gateway(
        tmp_path,
        [
            {"speed": 60, "date": "2026-12-10 10:00:00"},
            {"date": "2026-12-10 11:00:00"},
            {"speed": "bad", "date": "2026-12-10 12:00:00"},
            {"speed": float("inf"), "date": "2026-12-10 13:00:00"},
        ],
    )
    assert gateway.get_summary()["average_speed"] == 60.0
    records = gateway.get_records()
    assert "speed" not in records[1]
    assert "speed" not in records[2]
    assert "speed" not in records[3]
