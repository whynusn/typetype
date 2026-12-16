"""ADR-682：会话落盘失败降级——保存失败不等于成绩丢失。

探针背景：bridge 先写 totals 再写 history，任一 store 抛
OSError（磁盘满/只读目录）即抛穿 Qt 槽：totals 失败时
history 连尝试都没有、pending 段号/成绩文本已被清掉；
history 失败时 totals 已计数、记录丢失且无重试状态，
信号也不再发出。网关此前无任何暂存。
"""

from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.application.gateways.typing_totals_gateway import (
    TypingTotalsGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class FlakyHistoryStore:
    def __init__(self, records=None):
        self.data = {"version": 1, "records": list(records or [])}
        self.fail = False

    def load(self):
        return {"version": 1, "records": list(self.data["records"])}

    def save(self, data):
        if self.fail:
            raise OSError(28, "No space left on device")
        self.data = {"version": 1, "records": list(data["records"])}


class FlakyTotalsStore:
    def __init__(self):
        self.data = {"total_chars": 0, "daily": {}}
        self.fail = False

    def load(self):
        return {
            "total_chars": self.data["total_chars"],
            "daily": dict(self.data["daily"]),
        }

    def save(self, data):
        if self.fail:
            raise OSError(28, "No space left on device")
        self.data = {"total_chars": data["total_chars"], "daily": dict(data["daily"])}


def _record(chars=100):
    return {"date": "2026-12-10 23:00:00", "charNum": chars, "speed": 80.0}


def test_history_failure_pending_visible_and_retried_once():
    store = FlakyHistoryStore()
    gateway = TypingHistoryGateway(store)
    store.fail = True
    assert gateway.append_record(_record()) is False
    # 读路径含暂存：成绩不因落盘失败从界面消失。
    assert gateway.get_count() == 1
    assert gateway.get_summary()["total_chars"] == 100
    assert store.data["records"] == []
    store.fail = False
    assert gateway.flush_pending() is True
    assert len(store.data["records"]) == 1
    # 再次 flush 不重复落盘。
    assert gateway.flush_pending() is True
    assert gateway.get_count() == 1


def test_history_pending_order_and_next_append_retries():
    store = FlakyHistoryStore()
    gateway = TypingHistoryGateway(store)
    store.fail = True
    assert gateway.append_record(_record(100)) is False
    assert gateway.append_record(_record(200)) is False
    assert [r["charNum"] for r in gateway.get_records()] == [200, 100]
    store.fail = False
    assert gateway.append_record(_record(300)) is True
    assert [r["charNum"] for r in store.data["records"]] == [300, 200, 100]


def test_totals_failure_pending_counted_once_after_retry():
    store = FlakyTotalsStore()
    gateway = TypingTotalsGateway(store, today_provider=lambda: date(2026, 12, 10))
    store.fail = True
    assert gateway.record_session(100) is False
    assert gateway.total_chars == 100
    assert gateway.today_chars == 100
    assert store.data["total_chars"] == 0
    assert gateway.record_session(50) is False
    assert gateway.total_chars == 150
    store.fail = False
    # 0 增量也触发重试，且不重复计数。
    assert gateway.record_session(0) is True
    assert store.data == {"total_chars": 150, "daily": {"2026-12-10": 150}}
    assert gateway.total_chars == 150


def test_totals_pending_across_days_keeps_daily_keys():
    store = FlakyTotalsStore()
    today = [date(2026, 12, 10)]
    gateway = TypingTotalsGateway(store, today_provider=lambda: today[0])
    store.fail = True
    gateway.record_session(10)
    today[0] = date(2026, 12, 11)
    gateway.record_session(20)
    store.fail = False
    assert gateway.flush_pending() is True
    assert store.data["daily"] == {"2026-12-10": 10, "2026-12-11": 20}
    assert gateway.today_chars == 20
    assert gateway.total_chars == 30


def test_set_max_records_failure_does_not_raise_and_reads_trimmed():
    store = FlakyHistoryStore([_record(i) for i in range(5)])
    gateway = TypingHistoryGateway(store, max_records=5)
    store.fail = True
    assert gateway.set_max_records(2) is False
    assert gateway.get_count() == 2
    store.fail = False
    assert gateway.set_max_records(2) is True
    assert len(store.data["records"]) == 2


def test_bridge_attempts_both_and_always_emits():
    code = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    start = code.index("def _on_history_record")
    body = code[start : code.index("def flush_pending_session_data", start)]
    assert "record_session(char_count)" in body
    assert "append_record(record)" in body
    assert body.index("append_record(record)") < body.index(
        "typingHistorySummaryChanged.emit()"
    )
    assert "historyRecordUpdated.emit(record)" in body
    # 退出前重试暂存落盘。
    main = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
    assert "runtime.bridge.flush_pending_session_data()" in main
