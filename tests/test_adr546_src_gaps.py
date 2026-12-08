"""ADR-546：src/ 三处 90%+ 叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-545 轮，
hidden_files/coverage_adr545_src.txt）——src/ 整体 81%，仅余四处
90%+ 叶模块带缺失行/弧：

- typing_history_gateway.py 98%（718 句 / 250 分支）：append 截断
  分支（32 行）、get_count（41 行）、_load_normalized 非 list
  记录回空（3490 行）、_parse_record_datetime 非 str/空串回 None
  （4250 行）与 fromisoformat 失败回退 date_key（4254-4262 行）、
  小时/周/月三路趋势里日期非法跳过（1173->1171、1998->1996、
  2825->2823 弧）与零字场跳过正确率收集（1264->1270、2089->2095、
  2916->2922 弧）未走过。
- char_stats_adapter.py 90%（735 句 / 132 分支）：_normalized_weights
  的空权重与不可转值跳过、_on_weak_chars_failed 的两路、
  _dispatch_weak_chars_query 的四路守卫与整 worker 路、
  generateWeakPractice 的 worker 路、loadWeakChars 的无服务与去抖
  返回、restoreSnapshot 的恢复校验失败、build/exportDailyTrend 与
  exportDailyDetail（Guarded）的服务抛错、preview/importDailyDetail
  的无服务、previewDailyDetailRestore 的读文件失败与预览校验失败、
  exportDailyCharHistory 的轨迹损坏分支未走过。
- ai_text_worker.py 89%（27 句）：run() 的任务抛错分支（45-47 行）
  未走过。
- pinning.py 98%（60 句）与 text_load_coordinator.py 99%（413 句）
  的剩余行/弧经判定不可达，见 ADR-546 文档已知局限，不写假测试。

生产代码一字未动，QML 一字未动；全部进程内无网络收口。
"""

from datetime import date, datetime
from unittest.mock import MagicMock

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.workers.ai_text_worker import AiTextWorker
from tests.sync_thread_pool import SyncThreadPool


# ---------------------------------------------------------------------------
# 历史网关
# ---------------------------------------------------------------------------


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


class _NonListRecordStore:
    """load() 返回非 list 的 records，命中 _load_normalized 回空分支。"""

    def load(self):
        return {"version": 1, "records": "not-a-list"}

    def save(self, data):
        pass


def _record(date_text, chars, time_seconds=None, wrong=None):
    record = {"date": date_text, "charNum": chars}
    if time_seconds is not None:
        record["time"] = time_seconds
    if wrong is not None:
        record["wrongNum"] = wrong
    return record


def _gateway_with_mixed_records():
    """三路趋势共用种子：有效 20 字（0 错）+ 零字场 + 有效 10 字
    （5 错）+ 日期非法 999 字（应整条跳过）。"""
    return TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:15:00", 20, wrong=0),
                _record("2026-07-09 10:30:00", 0),
                _record("2026-07-09 11:00:00", 10, wrong=5),
                _record("not-a-date", 999),
            ]
        ),
        today_provider=lambda: date(2026, 7, 9),
    )


def test_append_truncates_records_to_max_records():
    gateway = TypingHistoryGateway(InMemoryTypingHistoryStore([]), max_records=2)
    gateway.append_record(_record("2026-07-09 10:00:00", 1))
    gateway.append_record(_record("2026-07-09 10:01:00", 2))
    gateway.append_record(_record("2026-07-09 10:02:00", 3))

    records = gateway.get_records()
    assert len(records) == 2
    assert [r["charNum"] for r in records] == [3, 2]


def test_get_count_returns_record_count():
    gateway = TypingHistoryGateway(
        InMemoryTypingHistoryStore(
            [
                _record("2026-07-09 10:00:00", 1),
                _record("2026-07-09 10:01:00", 2),
                _record("2026-07-09 10:02:00", 3),
            ]
        )
    )
    assert gateway.get_count() == 3


def test_load_normalized_non_list_records_becomes_empty():
    gateway = TypingHistoryGateway(_NonListRecordStore())
    assert gateway.get_count() == 0
    assert gateway.get_records() == []


def test_parse_record_datetime_rejects_non_string_and_empty():
    parse = TypingHistoryGateway._parse_record_datetime
    assert parse(None) is None
    assert parse("") is None
    assert parse(123) is None


def test_parse_record_datetime_falls_back_to_date_key():
    parse = TypingHistoryGateway._parse_record_datetime
    assert parse("2026-07-06 garbage") == datetime(2026, 7, 6, 0, 0)
    assert parse("2026-07-06T15:00:00") == datetime(2026, 7, 6, 15, 0, 0)


def test_parse_record_datetime_invalid_date_key_returns_none():
    parse = TypingHistoryGateway._parse_record_datetime
    assert parse("2026-13-40 garbage") is None
    assert parse("short") is None


def test_hourly_trend_skips_unparseable_dates_and_zero_char_accuracy():
    trend = _gateway_with_mixed_records().get_trend("hour")

    assert len(trend) == 24
    assert sum(item["sessions"] for item in trend) == 3
    bucket_10 = next(i for i in trend if i["date"] == "2026-07-09 10:00")
    assert bucket_10["sessions"] == 2
    assert bucket_10["chars"] == 20
    assert bucket_10["avgAccuracy"] == 100.0
    bucket_11 = next(i for i in trend if i["date"] == "2026-07-09 11:00")
    assert bucket_11["sessions"] == 1
    assert bucket_11["chars"] == 10
    assert bucket_11["avgAccuracy"] == 50.0


def test_weekly_trend_skips_unparseable_dates_and_zero_char_accuracy():
    trend = _gateway_with_mixed_records().get_trend("week")

    assert len(trend) == 12
    assert sum(item["sessions"] for item in trend) == 3
    bucket = next(i for i in trend if i["date"] == "2026-W28")
    assert bucket["sessions"] == 3
    assert bucket["chars"] == 30
    assert bucket["avgAccuracy"] == 75.0


def test_monthly_trend_skips_unparseable_dates_and_zero_char_accuracy():
    trend = _gateway_with_mixed_records().get_trend("month")

    assert len(trend) == 12
    assert sum(item["sessions"] for item in trend) == 3
    bucket = next(i for i in trend if i["date"] == "2026-07")
    assert bucket["sessions"] == 3
    assert bucket["chars"] == 30
    assert bucket["avgAccuracy"] == 75.0


# ---------------------------------------------------------------------------
# 字符统计适配器
# ---------------------------------------------------------------------------


def _adapter_with_service(service=None):
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    return adapter


class _FakeStat:
    def __init__(self, payload):
        self._payload = payload

    def to_dict(self):
        return self._payload


def test_normalized_weights_empty_and_none_return_none():
    adapter = _adapter_with_service(MagicMock())
    assert adapter._normalized_weights(None) is None
    assert adapter._normalized_weights({}) is None


def test_normalized_weights_sorts_and_skips_unconvertible_values():
    adapter = _adapter_with_service(MagicMock())
    assert adapter._normalized_weights({"b": 2, "a": "1.5"}) == (
        ("a", 1.5),
        ("b", 2.0),
    )
    assert adapter._normalized_weights({"a": "bad", "b": 2}) == (("b", 2.0),)


def test_on_weak_chars_failed_matching_signature_triggers_rerun():
    adapter = _adapter_with_service(MagicMock())
    called = []
    adapter._dispatch_weak_chars_query = lambda: called.append(1)
    adapter._latest_requested = (10, "error_rate", None)
    adapter._rerun_after_inflight = True
    adapter._inflight = True

    adapter._on_weak_chars_failed("boom", (10, "error_rate", None))

    assert adapter._inflight is False
    assert adapter._rerun_after_inflight is False
    assert called == [1]


def test_on_weak_chars_failed_stale_signature_still_reruns():
    adapter = _adapter_with_service(MagicMock())
    called = []
    adapter._dispatch_weak_chars_query = lambda: called.append(1)
    adapter._latest_requested = (10, "error_rate", None)
    adapter._rerun_after_inflight = True
    adapter._inflight = True

    adapter._on_weak_chars_failed("boom", (5, "error_rate", None))

    assert adapter._inflight is False
    assert called == [1]


def test_on_weak_chars_failed_without_rerun_flag_does_not_redispatch():
    adapter = _adapter_with_service(MagicMock())
    called = []
    adapter._dispatch_weak_chars_query = lambda: called.append(1)
    adapter._latest_requested = (10, "error_rate", None)
    adapter._rerun_after_inflight = False
    adapter._inflight = True

    adapter._on_weak_chars_failed("boom", (10, "error_rate", None))

    assert adapter._inflight is False
    assert called == []


def test_dispatch_weak_chars_query_returns_without_service_or_pending():
    adapter = _adapter_with_service(MagicMock())
    adapter._pending_args = None
    adapter._dispatch_weak_chars_query()
    assert adapter._inflight is False

    no_service = _adapter_with_service(None)
    no_service._pending_args = (10, "error_rate", None)
    no_service._dispatch_weak_chars_query()
    assert no_service._inflight is False


def test_dispatch_weak_chars_query_marks_rerun_when_inflight():
    adapter = _adapter_with_service(MagicMock())
    adapter._pending_args = (10, "error_rate", None)
    adapter._latest_requested = (10, "error_rate", None)
    adapter._inflight = True

    adapter._dispatch_weak_chars_query()

    assert adapter._rerun_after_inflight is True
    assert adapter._thread_pool.started_workers == []


def test_dispatch_weak_chars_query_returns_on_signature_mismatch():
    adapter = _adapter_with_service(MagicMock())
    adapter._pending_args = (10, "error_rate", None)
    adapter._latest_requested = (5, "error_rate", None)

    adapter._dispatch_weak_chars_query()

    assert adapter._inflight is False
    assert adapter._thread_pool.started_workers == []


def test_dispatch_weak_chars_query_runs_worker_and_emits():
    service = MagicMock()
    service.get_weakest_chars.return_value = [_FakeStat({"ch": "x", "count": 1})]
    adapter = _adapter_with_service(service)
    emitted = []
    adapter.weakestCharsLoaded.connect(emitted.append)
    adapter._pending_args = (10, "error_rate", None)
    adapter._latest_requested = (10, "error_rate", None)

    adapter._dispatch_weak_chars_query()

    assert emitted == [[{"ch": "x", "count": 1}]]
    assert adapter._inflight is False


def test_generate_weak_practice_runs_worker_and_emits():
    service = MagicMock()
    service.get_weakest_chars.return_value = []
    adapter = _adapter_with_service(service)
    emitted = []
    adapter.weakPracticeGenerated.connect(emitted.append)

    adapter.generateWeakPractice()

    assert len(emitted) == 1
    assert emitted[0]["text"] == ""
    assert emitted[0]["totalChars"] == 0


def test_load_weak_chars_without_service_emits_failure():
    # ADR-639：无服务回失败，不再发空列表冒充无记录。
    adapter = _adapter_with_service(None)
    emitted = []
    failed = []
    adapter.weakestCharsLoaded.connect(emitted.append)
    adapter.weakestCharsLoadFailed.connect(failed.append)

    adapter.loadWeakChars()

    assert emitted == []
    assert len(failed) == 1 and failed[0]


def test_load_weak_chars_sets_pending_args_and_starts_timer():
    adapter = _adapter_with_service(MagicMock())
    timer = MagicMock()
    timer.isActive.return_value = False
    adapter._debounce_timer = timer

    adapter.loadWeakChars(10, "error_rate", None)

    assert adapter._pending_args == (10, "error_rate", None)
    assert adapter._latest_requested == (10, "error_rate", None)
    timer.start.assert_called_once()


def test_load_weak_chars_duplicate_signature_while_timer_active_returns():
    adapter = _adapter_with_service(MagicMock())
    timer = MagicMock()
    timer.isActive.return_value = True
    adapter._debounce_timer = timer
    called = []
    adapter._dispatch_weak_chars_query = lambda: called.append(1)
    adapter._latest_requested = (10, "error_rate", None)
    adapter._pending_args = (10, "error_rate", None)

    adapter.loadWeakChars(10, "error_rate", None)

    assert called == []
    assert adapter._pending_args == (10, "error_rate", None)
    timer.start.assert_not_called()


def test_restore_snapshot_value_error_reports_failure(tmp_path):
    service = MagicMock()
    service.preview_restore.return_value = {"deleted": 1, "deleted_chars": ["a"]}
    service.restore_snapshot.side_effect = ValueError("bad snapshot")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsSyncRestoreFailed.connect(failed.append)
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text('{"kind": "snapshot"}', encoding="utf-8")

    adapter.restoreSnapshot(str(snapshot))

    assert len(failed) == 1
    assert "快照校验失败" in failed[0]


def test_build_daily_trend_service_value_error_reports_failure():
    service = MagicMock()
    service.daily_totals.side_effect = ValueError("bad range")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyTrendFailed.connect(failed.append)

    adapter.buildDailyTrend(days=7)

    assert len(failed) == 1
    assert "按日趋势参数非法" in failed[0]


def test_export_daily_trend_service_type_error_reports_failure(tmp_path):
    service = MagicMock()
    service.daily_totals.side_effect = TypeError("bad type")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyTrendExportFailed.connect(failed.append)

    adapter.exportDailyTrend(str(tmp_path / "trend.json"), days=7)

    assert len(failed) == 1
    assert "按日趋势参数非法" in failed[0]


def test_export_daily_detail_service_type_error_reports_failure(tmp_path):
    service = MagicMock()
    service.export_daily_detail.side_effect = TypeError("bad type")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyDetailExportFailed.connect(failed.append)

    adapter.exportDailyDetail(str(tmp_path / "detail.json"), days=7)

    assert len(failed) == 1
    assert "按日明细参数非法" in failed[0]


def test_export_daily_detail_guarded_service_value_error_reports_failure(
    tmp_path,
):
    service = MagicMock()
    service.export_daily_detail.side_effect = ValueError("bad range")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyDetailGuardedExportFailed.connect(failed.append)

    adapter.exportDailyDetailGuarded(str(tmp_path / "detail.json"), days=7)

    assert len(failed) == 1
    assert "按日明细参数非法" in failed[0]


def test_export_daily_detail_guarded_corrupt_ledger_reports_failure(tmp_path):
    service = MagicMock()
    service.export_daily_detail.return_value = {
        "entries": [{"day": "2026-12-01"}],
    }
    service.list_daily_export_ledger.return_value = {
        "ledger_supported": True,
        "entries": [{"fingerprint": "abc"}],
    }
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyDetailGuardedExportFailed.connect(failed.append)

    adapter.exportDailyDetailGuarded(str(tmp_path / "detail.json"), days=7)

    assert len(failed) == 1
    assert "按日明细账本损坏" in failed[0]


def test_preview_daily_detail_import_without_service_reports_failure(tmp_path):
    adapter = _adapter_with_service(None)
    failed = []
    adapter.charStatsDailyDetailFailed.connect(failed.append)

    adapter.previewDailyDetailImport(str(tmp_path / "detail.json"))

    assert failed == ["字符统计服务不可用，无法预览按日明细导入"]


def test_import_daily_detail_without_service_reports_failure(tmp_path):
    adapter = _adapter_with_service(None)
    failed = []
    adapter.charStatsDailyDetailFailed.connect(failed.append)

    adapter.importDailyDetail(str(tmp_path / "detail.json"))

    assert failed == ["字符统计服务不可用，无法导入按日明细"]


def test_preview_daily_detail_restore_unreadable_file_reports_failure(tmp_path):
    adapter = _adapter_with_service(MagicMock())
    failed = []
    adapter.charStatsDailyDetailRestoreFailed.connect(failed.append)

    adapter.previewDailyDetailRestore(str(tmp_path / "missing.json"))

    assert len(failed) == 1
    assert "无法读取按日明细文件" in failed[0]


def test_preview_daily_detail_restore_service_value_error_reports_failure(
    tmp_path,
):
    service = MagicMock()
    service.preview_daily_restore.side_effect = ValueError("bad payload")
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyDetailRestoreFailed.connect(failed.append)
    payload = tmp_path / "detail.json"
    payload.write_text('{"kind": "daily-detail"}', encoding="utf-8")

    adapter.previewDailyDetailRestore(str(payload))

    assert len(failed) == 1
    assert "按日明细校验失败" in failed[0]


def test_export_daily_char_history_missing_keys_reports_corrupt(tmp_path):
    service = MagicMock()
    service.daily_char_history.return_value = {
        "char": "a",
        "start_day": "2026-12-01",
        "end_day": "2026-12-03",
        "days_in_range": 3,
        "series": [],
    }
    adapter = _adapter_with_service(service)
    failed = []
    adapter.charStatsDailyCharHistoryExportFailed.connect(failed.append)

    adapter.exportDailyCharHistory(
        "a", "2026-12-01", "2026-12-03", str(tmp_path / "history.json")
    )

    assert len(failed) == 1
    assert "单字轨迹损坏" in failed[0]


# ---------------------------------------------------------------------------
# AI 文本 Worker
# ---------------------------------------------------------------------------


def test_ai_text_worker_task_failure_emits_failed_and_finished():
    def _failing_task(on_chunk):
        raise RuntimeError("boom")

    worker = AiTextWorker(task=_failing_task)
    failed = []
    finished = []
    worker.signals.failed.connect(failed.append)
    worker.signals.finished.connect(lambda: finished.append(1))

    worker.run()

    assert failed == ["AI 生成文本失败：操作未完成，请稍后重试"]  # ADR-638
    assert finished == [1]
