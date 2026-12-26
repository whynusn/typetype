"""ADR-717：text/upload/char_stats 直达面形状收口。

探针：exportSnapshot delta="false" 推进水位、allow_overlap="false"
绕重叠守卫、dry_run="false" 反向误判、weights 非 dict 裸崩、
path 家族先派发 worker 后崩、days 十万字 repr 进失败信号、
requestLoadText 空键冒充默认源、slice_size 非 int 裸崩、回包
text_id 巨数溢出 Qt int、upload to_local="false" 写文件、
title 十万字落盘 config。
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.application.usecases.load_text_usecase import TextLoadPlan
from src.backend.config.text_source_config import TextSourceEntry
from src.backend.models.dto.text_session import TextKind
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.upload_text_adapter import UploadTextAdapter
from src.backend.presentation.bridge import Bridge
from tests.sync_thread_pool import SyncThreadPool

HUGE = "x" * 100_000
POISON_PATHS = [None, [], {}, True, 123, "", HUGE, "a\x00b"]


def _cs(service=None):
    adapter = CharStatsAdapter(char_stats_service=service or MagicMock())
    adapter._thread_pool = SyncThreadPool()
    return adapter


def _collect(adapter, name):
    got = []
    getattr(adapter, name).connect(got.append)
    return got


# --- char_stats: bool 只认真 bool，整动作拒绝 ---


@pytest.mark.parametrize("delta", ["false", "true", 1, 0, None, []])
def test_export_snapshot_poison_delta_rejected(tmp_path, delta):
    service = MagicMock()
    adapter = _cs(service)
    failed = _collect(adapter, "charStatsSyncExportFailed")
    target = tmp_path / "s.json"
    adapter.exportSnapshot(str(target), delta=delta)
    assert failed and len(failed[0]) <= 512
    service.prepare_delta_snapshot.assert_not_called()
    service.export_snapshot.assert_not_called()
    service.confirm_delta_export.assert_not_called()
    assert not target.exists()


def test_export_snapshot_legal_delta_and_full(tmp_path):
    service = MagicMock()
    service.prepare_delta_snapshot.return_value = {"entries": [1]}
    service.export_snapshot.return_value = {"entries": []}
    adapter = _cs(service)
    done = _collect(adapter, "charStatsSyncExported")
    adapter.exportSnapshot(str(tmp_path / "d.json"), delta=True)
    service.confirm_delta_export.assert_called_once()
    adapter.exportSnapshot(str(tmp_path / "f.json"), delta=False)
    assert [d["kind"] for d in done] == ["delta", "full"]


@pytest.mark.parametrize("dry_run", ["false", 1, None])
def test_import_snapshot_poison_dry_run_rejected(tmp_path, dry_run):
    service = MagicMock()
    adapter = _cs(service)
    failed = _collect(adapter, "charStatsSyncImportFailed")
    src = tmp_path / "in.json"
    src.write_text("{}", encoding="utf-8")
    adapter.importSnapshot(str(src), dry_run=dry_run)
    assert failed
    service.preview_import.assert_not_called()
    service.import_snapshot.assert_not_called()


def _guarded_service():
    service = MagicMock()
    service.export_daily_detail.return_value = {"entries": [{"day": "2026-01-01"}]}
    service.list_daily_export_ledger.return_value = {
        "ledger_supported": True,
        "entries": [
            {
                "fingerprint": "abc",
                "start_day": "2020-01-01",
                "end_day": "2030-01-01",
                "row_count": 1,
                "exported_at": "2026-01-01T00:00:00",
            }
        ],
    }
    service.record_daily_export.return_value = {
        "recorded": True,
        "ledger_supported": True,
    }
    return service


@pytest.mark.parametrize("allow", ["false", 1, None])
def test_guarded_poison_allow_overlap_rejected(tmp_path, allow):
    service = _guarded_service()
    adapter = _cs(service)
    failed = _collect(adapter, "charStatsDailyDetailGuardedExportFailed")
    target = tmp_path / "g.json"
    adapter.exportDailyDetailGuarded(str(target), 30, allow)
    assert failed and not target.exists()
    service.record_daily_export.assert_not_called()


def test_guarded_legal_overlap_still_blocked_and_allowed(tmp_path):
    service = _guarded_service()
    adapter = _cs(service)
    blocked = _collect(adapter, "charStatsDailyDetailGuardBlocked")
    done = _collect(adapter, "charStatsDailyDetailGuardedExported")
    adapter.exportDailyDetailGuarded(str(tmp_path / "g.json"), 30, False)
    assert blocked and not done
    adapter.exportDailyDetailGuarded(str(tmp_path / "g.json"), 30, True)
    assert done


# --- char_stats: path 家族派发前拒绝 ---

_PATH_METHODS = [
    ("exportSnapshot", "charStatsSyncExportFailed"),
    ("importSnapshot", "charStatsSyncImportFailed"),
    ("previewRestoreSnapshot", "charStatsSyncRestoreFailed"),
    ("restoreSnapshot", "charStatsSyncRestoreFailed"),
    ("exportReport", "charStatsReportExportFailed"),
    ("exportDailyTrend", "charStatsDailyTrendExportFailed"),
    ("exportDailyCharRanking", "charStatsDailyRankingExportFailed"),
    ("exportDailyDetail", "charStatsDailyDetailExportFailed"),
    ("exportDailyExportLedger", "charStatsDailyExportLedgerExportFailed"),
    ("exportDailyImportReceipts", "charStatsDailyImportReceiptsExportFailed"),
    ("previewDailyDetailImport", "charStatsDailyDetailFailed"),
    ("importDailyDetail", "charStatsDailyDetailFailed"),
    ("previewDailyDetailRestore", "charStatsDailyDetailRestoreFailed"),
    ("restoreDailyDetail", "charStatsDailyDetailRestoreFailed"),
]


@pytest.mark.parametrize(("method", "signal"), _PATH_METHODS)
@pytest.mark.parametrize("path", POISON_PATHS)
def test_path_family_poison_rejected_before_dispatch(method, signal, path):
    service = MagicMock()
    adapter = _cs(service)
    failed = _collect(adapter, signal)
    getattr(adapter, method)(path)
    assert failed and len(failed[0]) <= 512
    assert adapter._thread_pool.started_workers == []
    assert service.method_calls == []


def test_restore_poison_backup_path_rejected(tmp_path):
    service = MagicMock()
    adapter = _cs(service)
    failed = _collect(adapter, "charStatsSyncRestoreFailed")
    src = tmp_path / "in.json"
    src.write_text("{}", encoding="utf-8")
    adapter.restoreSnapshot(str(src), backup_path=[])
    assert failed and service.method_calls == []


# --- char_stats: weights / 弱字参数 ---


@pytest.mark.parametrize(
    "weights", ["abc", [1], 123, {f"k{i}": 1.0 for i in range(65)}]
)
def test_load_weak_chars_poison_weights_no_crash(weights):
    adapter = _cs()
    failed = _collect(adapter, "weakestCharsLoadFailed")
    adapter.loadWeakChars(10, "error_rate", weights)
    assert failed and adapter._pending_args is None


@pytest.mark.parametrize("weights", ["abc", [1], 123])
def test_generate_poison_weights_no_crash(weights):
    adapter = _cs()
    failed = _collect(adapter, "weakPracticeFailed")
    adapter.generateWeakPractice(weights=weights)
    assert failed and adapter._thread_pool.started_workers == []


def test_weights_cleaned_before_dispatch():
    adapter = _cs()
    adapter.loadWeakChars(
        10,
        "weighted",
        {"error_rate": 0.6, "bad": HUGE, 1: 1.0, "x" * 100: 1.0, "nan": float("nan")},
    )
    assert adapter._pending_args == (10, "weighted", {"error_rate": 0.6})


@pytest.mark.parametrize(
    "kwargs",
    [
        {"n": None},
        {"n": "10"},
        {"n": True},
        {"n": 10**30},
        {"n": 0},
        {"sort_mode": None},
        {"sort_mode": HUGE},
        {"sort_mode": "bogus"},
    ],
)
def test_load_weak_chars_poison_params(kwargs):
    adapter = _cs()
    failed = _collect(adapter, "weakestCharsLoadFailed")
    adapter.loadWeakChars(**kwargs)
    assert failed and adapter._pending_args is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"repetitions": "x"},
        {"repetitions": 0},
        {"line_length": None},
        {"seed": "false"},
        {"seed": True},
        {"seed": -1},
        {"weighted_repetitions": "false"},
        {"weighted_repetitions": 1},
    ],
)
def test_generate_poison_params(kwargs):
    adapter = _cs()
    failed = _collect(adapter, "weakPracticeFailed")
    adapter.generateWeakPractice(**kwargs)
    assert failed and adapter._thread_pool.started_workers == []


# --- char_stats: days/top_n/日期/单字 ---


@pytest.mark.parametrize(
    ("method", "args", "signal"),
    [
        ("buildDailyTrend", (HUGE,), "charStatsDailyTrendFailed"),
        ("buildDailyTrend", ([],), "charStatsDailyTrendFailed"),
        ("buildDailyTrend", (30, HUGE), "charStatsDailyTrendFailed"),
        ("buildDailyTrend", (30, "2026-13-01"), "charStatsDailyTrendFailed"),
        ("buildReport", (HUGE, 5), "charStatsReportFailed"),
        ("buildReport", (10, []), "charStatsReportFailed"),
        ("buildReport", (True, 5), "charStatsReportFailed"),
        ("buildDailyCharRanking", (HUGE, 10, 5), "charStatsDailyRankingFailed"),
        (
            "loadDailyRangeSummary",
            (HUGE, "2026-01-01"),
            "charStatsDailyRangeSummaryFailed",
        ),
        (
            "loadDailyRangeSummary",
            ("2026-01-02", "2026-01-01"),
            "charStatsDailyRangeSummaryFailed",
        ),
        ("previewDailyDetailDelete", (None, []), "charStatsDailyDetailDeleteFailed"),
        ("deleteDailyDetail", ("2026-01-01", HUGE), "charStatsDailyDetailDeleteFailed"),
        (
            "loadDailyCharHistory",
            (HUGE, "2026-01-01", "2026-01-02"),
            "charStatsDailyCharHistoryFailed",
        ),
        (
            "loadDailyCharHistory",
            ("ab", "2026-01-01", "2026-01-02"),
            "charStatsDailyCharHistoryFailed",
        ),
        (
            "loadDailyRangeComparison",
            ("2026-01-01", "2026-01-02", HUGE, "2026-01-03"),
            "charStatsDailyRangeComparisonFailed",
        ),
    ],
)
def test_numeric_date_poison_rejected_bounded(method, args, signal):
    service = MagicMock()
    adapter = _cs(service)
    failed = _collect(adapter, signal)
    getattr(adapter, method)(*args)
    assert failed and len(failed[0]) <= 512
    assert adapter._thread_pool.started_workers == []
    assert service.method_calls == []


def test_weak_payload_guards():
    adapter = _cs()
    failed = _collect(adapter, "weakestCharsLoadFailed")
    adapter._latest_requested = (10, "error_rate", None)
    adapter._on_weak_chars_loaded("not-a-list", (10, "error_rate", None))
    assert failed
    practice_failed = _collect(adapter, "weakPracticeFailed")
    adapter._on_weak_practice_generated(["not-a-dict"])
    assert practice_failed
    guarded_failed = _collect(adapter, "charStatsDailyDetailGuardedExportFailed")
    adapter._on_daily_detail_guarded_result("junk")
    assert guarded_failed


# --- text adapter ---


def _text_adapter():
    config = MagicMock()
    config.text_source_config.default_key = "builtin"
    config.text_source_config.sources = {}
    usecase = MagicMock()
    usecase.plan_load.return_value = TextLoadPlan(
        source_entry=TextSourceEntry(key="local", label="Local", local_path="x.txt")
    )
    adapter = TextAdapter(runtime_config=config, load_text_usecase=usecase)
    pool = MagicMock()
    pool.started = []
    pool.start.side_effect = pool.started.append
    adapter._thread_pool = pool
    return adapter, usecase, pool


@pytest.mark.parametrize("key", ["", None, [], {}, True, HUGE])
def test_request_load_text_poison_key_no_default_impersonation(key):
    adapter, usecase, pool = _text_adapter()
    failed = _collect(adapter, "textLoadFailed")
    adapter.requestLoadText(key)
    assert failed and len(failed[0]) <= 512
    usecase.plan_load.assert_not_called()
    assert pool.started == []


def test_request_load_text_legal_unchanged():
    adapter, usecase, pool = _text_adapter()
    adapter.requestLoadText("local")
    usecase.plan_load.assert_called_once_with("local")
    assert len(pool.started) == 1


@pytest.mark.parametrize("slice_size", [None, "10", [], True, 3.7, 0, -1, 10**30])
def test_build_sessions_poison_slice_size(slice_size):
    adapter, _, _ = _text_adapter()
    assert (
        adapter.buildFileTextSession(
            "f.txt", TextKind.LOCAL_ARTICLE, "a1", "t", "v1", slice_size
        )
        is None
    )
    assert (
        adapter.buildProviderTextSession(
            MagicMock(), TextKind.LOCAL_ARTICLE, "a1", "t", "v1", slice_size
        )
        is None
    )
    adapter.attachTextSession(MagicMock(), slice_size)
    assert adapter.text_session_usecase is None
    assert adapter.get_text_session_segment(slice_size) is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"file_path": None},
        {"file_path": HUGE},
        {"kind": "local_article"},
        {"identifier": []},
        {"identifier": HUGE},
        {"version": HUGE},
        {"start_slice": None},
    ],
)
def test_build_file_session_poison_identity(kwargs):
    adapter, _, _ = _text_adapter()
    args = {
        "file_path": "f.txt",
        "kind": TextKind.LOCAL_ARTICLE,
        "identifier": "a1",
        "title": "t",
        "version": "v1",
        "slice_size": 10,
    }
    args.update(kwargs)
    assert adapter.buildFileTextSession(**args) is None


def test_on_text_loaded_poison_result():
    adapter, _, _ = _text_adapter()
    loaded, failed = [], _collect(adapter, "textLoadFailed")
    adapter.textLoaded.connect(lambda *a: loaded.append(a))
    adapter._on_text_loaded(
        SimpleNamespace(text="hi", text_id=10**30, source_label=HUGE, segment_no=HUGE)
    )
    assert loaded[0][1] == -1 and len(loaded[0][2]) == 512
    assert len(adapter.segment_no) == 128
    for junk in [None, "str", 123, SimpleNamespace(text=None)]:
        adapter._on_text_loaded(junk)
    assert len(failed) == 4
    adapter._on_text_load_failed(HUGE)
    adapter._on_text_load_failed(None)
    assert len(failed[-2]) == 512 and failed[-1]


def test_on_text_loaded_legal_unchanged():
    adapter, _, _ = _text_adapter()
    loaded = []
    adapter.textLoaded.connect(lambda *a: loaded.append(a))
    adapter._on_text_loaded(
        SimpleNamespace(text="hi", text_id=42, source_label="源", segment_no="1/2")
    )
    assert loaded == [("hi", 42, "源")] and adapter.segment_no == "1/2"


# --- upload adapter ---


def _upload(tmp_path):
    config = MagicMock()
    adapter = UploadTextAdapter(runtime_config=config, texts_dir=str(tmp_path))
    results = []
    adapter.uploadFinished.connect(lambda *a: results.append(a))
    return adapter, config, results


@pytest.mark.parametrize("to_local", ["false", "true", 1, None, []])
def test_upload_poison_to_local_writes_nothing(tmp_path, to_local):
    adapter, config, results = _upload(tmp_path)
    adapter.upload("t", "body", "k", to_local, False)
    assert results[-1][0] is False
    assert os.listdir(tmp_path) == []
    config.update_text_source.assert_not_called()


def test_upload_from_file_poison_to_local(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("hello", encoding="utf-8")
    adapter, config, results = _upload(tmp_path / "out")
    adapter.upload_from_file("t", str(src), "k", "false", False)
    assert results[-1][0] is False
    config.update_text_source.assert_not_called()


def test_upload_huge_title_truncated_before_config(tmp_path):
    adapter, config, results = _upload(tmp_path)
    adapter.upload(HUGE, "body", "k", True, False)
    assert results[-1][0] is True
    label = config.update_text_source.call_args[0][1]
    assert len(label) == 512


@pytest.mark.parametrize(
    "args",
    [
        (None, "body", "k", True, False),
        ("t", None, "k", True, False),
        ("t", 123, "k", True, False),
        ("t", "body", None, True, False),
        ("t", "body", HUGE, True, False),
        ([], "body", "k", True, False),
    ],
)
def test_upload_poison_args(tmp_path, args):
    adapter, config, results = _upload(tmp_path)
    adapter.upload(*args)
    assert results[-1][0] is False
    config.update_text_source.assert_not_called()


@pytest.mark.parametrize("path", POISON_PATHS)
def test_upload_from_file_poison_path(tmp_path, path):
    adapter, config, results = _upload(tmp_path)
    adapter.upload_from_file("t", path, "k", True, False)
    assert results[-1][0] is False
    config.update_text_source.assert_not_called()


def test_upload_legal_unchanged(tmp_path):
    adapter, config, results = _upload(tmp_path)
    adapter.upload("标题", "正文", "custom", True, False)
    assert results[-1] == (True, "上传成功", 0)
    assert (tmp_path / "custom_标题.txt").read_text(encoding="utf-8") == "正文"


# --- bridge forwarding ---


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._text_adapter = MagicMock()
    bridge._char_stats_adapter = MagicMock()
    bridge._coordinator = MagicMock()
    return bridge


def test_bridge_weighted_and_seed_and_weights():
    bridge = _bridge()
    bridge.generateWeakPractice(weighted_repetitions="false", seed=True, weights=[])
    kwargs = bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs
    assert kwargs["weighted_repetitions"] is False
    assert kwargs["seed"] is None
    assert kwargs["weights"] == []
    bridge.generateWeakPractice(weighted_repetitions=1, seed=7, weights={})
    kwargs = bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs
    assert kwargs["weighted_repetitions"] is True
    assert kwargs["seed"] == 7 and kwargs["weights"] is None


def test_bridge_request_load_text_empty_key_no_state_clear():
    bridge = _bridge()
    bridge.requestLoadText("")
    bridge._text_adapter.requestLoadText.assert_not_called()
    bridge._coordinator.invalidate_request.assert_not_called()


def test_bridge_slice_entry_poison_no_crash():
    bridge = _bridge()
    bridge.startFileTextSession("/tmp/a.txt", "bogus", "a1", "t", "v1", 100)
    bridge.startFileTextSession("/tmp/a.txt", "local_article", "a1", "t", "v1", None)
    bridge.setupSliceMode("text", None, 1, 0, 0, 0, 1, "retry")
    bridge._text_adapter.startFileTextSession.assert_not_called()
