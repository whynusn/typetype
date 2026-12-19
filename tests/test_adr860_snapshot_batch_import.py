"""ADR-860：多快照批量干跑预览 + 一次合并全部。

此前快照封顶 1：拖入/粘贴/命令行/文件夹给多份 .json 只
预览第一份、其余静默丢弃。合并是 max 语义、幂等，多份
顺序合并安全；批量预览逐份对当前库干跑（零写盘）、逐份
结果回齐（一份坏不连累其余），成功份进设置页待合并
列表，「导入合并」一次合全部、失败份保留可重试。
"""

from pathlib import Path
from types import SimpleNamespace

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.utils.cli_args import evaluate_cli_args
from src.backend.utils.import_expand import classify_import_urls
from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)
from tests.sync_thread_pool import SyncThreadPool

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _service(tmp_path, name):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _snapshot_file(tmp_path, name, chars):
    service = _service(tmp_path, name + ".db")
    for ch in chars:
        service.accumulate(ch, 300.0, False)
    service.flush()
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    out = tmp_path / (name + ".json")
    adapter.exportSnapshot(str(out))
    assert out.exists()
    return out


def _adapter(tmp_path):
    target = _service(tmp_path, "target.db")
    adapter = CharStatsAdapter(char_stats_service=target)
    adapter._thread_pool = SyncThreadPool()
    batch, failed = [], []
    adapter.charStatsSyncBatchImported.connect(batch.append)
    adapter.charStatsSyncImportFailed.connect(failed.append)
    return target, adapter, batch, failed


def _rows(service):
    service.flush()
    return {stat.char: stat for stat in service._repo.get_all()}


def test_classify_snapshot_cap_twenty(tmp_path):
    urls = []
    for i in range(25):
        p = tmp_path / f"s{i}.json"
        p.write_text("{}", encoding="utf-8")
        urls.append(p.as_uri())
    groups = classify_import_urls(urls)
    assert groups[0][0] == "snapshot"
    assert len(groups[0][1]) == 20


def test_cli_twenty_snapshots_ok_and_inbox_160(tmp_path):
    snaps = []
    for i in range(20):
        p = tmp_path / f"s{i}.json"
        p.write_text("{}", encoding="utf-8")
        snaps.append(str(p))
    decision = evaluate_cli_args(snaps, "0.0.0")
    assert decision.exit_code is None
    config = tmp_path / "cfg"
    assert post_instance_request(config, ["/tmp/a.txt"] * 160) is True
    assert len(drain_instance_requests(config)[0]) == 160
    assert post_instance_request(config, ["/tmp/a.txt"] * 162) is False


def test_adapter_batch_preview_partial_failure_zero_write(tmp_path):
    good1 = _snapshot_file(tmp_path, "one", ["的", "是"])
    good2 = _snapshot_file(tmp_path, "two", ["我"])
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    target, adapter, batch, failed = _adapter(tmp_path)
    adapter.importSnapshots([str(good1), str(bad), str(good2)], dry_run=True)
    assert failed == []
    assert len(batch) == 1
    payload = batch[0]
    assert payload["dry_run"] is True
    assert payload["succeeded"] == 2
    assert payload["failed"] == 1
    assert [item["ok"] for item in payload["results"]] == [True, False, True]
    assert payload["results"][0]["new"] == 2
    assert "error" in payload["results"][1]
    assert _rows(target) == {}  # 干跑零写盘


def test_adapter_batch_merge_all_and_idempotent(tmp_path):
    good1 = _snapshot_file(tmp_path, "one", ["的", "是"])
    good2 = _snapshot_file(tmp_path, "two", ["我", "的"])
    target, adapter, batch, failed = _adapter(tmp_path)
    adapter.importSnapshots([str(good1), str(good2)], dry_run=False)
    assert failed == []
    assert batch[0]["succeeded"] == 2
    assert set(_rows(target)) == {"的", "是", "我"}
    adapter.importSnapshots([str(good1), str(good2)], dry_run=False)
    assert all(item["changed"] == 0 for item in batch[1]["results"])


def test_adapter_batch_invalid_params_rejected(tmp_path):
    _target, adapter, batch, failed = _adapter(tmp_path)
    for paths, dry in (
        ([], True),
        (["/tmp/a.json"] * 21, True),
        (["/tmp/a.json"], "yes"),
        ([42], True),
        ("not-a-list", True),
    ):
        adapter.importSnapshots(paths, dry_run=dry)
    assert batch == []
    assert len(failed) == 5


def test_adapter_batch_no_service_reports_each(tmp_path):
    adapter = CharStatsAdapter(char_stats_service=None)
    adapter._thread_pool = SyncThreadPool()
    batch = []
    adapter.charStatsSyncBatchImported.connect(batch.append)
    adapter.importSnapshots(["/tmp/a.json", "/tmp/b.json"], dry_run=True)
    assert batch[0]["succeeded"] == 0
    assert batch[0]["failed"] == 2
    assert all(not item["ok"] for item in batch[0]["results"])


def _bridge(adapter):
    from PySide6.QtCore import QObject

    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = adapter
    started = []
    bridge.charStatsSyncDropPreviewStarted.connect(lambda: started.append(True))
    return bridge, started


def test_bridge_drop_snapshot_files_batch():
    calls = []
    adapter = SimpleNamespace(
        snapshot_import_in_flight=False,
        importSnapshots=lambda p, d=False: calls.append((list(p), d)),
    )
    bridge, started = _bridge(adapter)
    urls = [f"file:///tmp/s{i}.json" for i in range(25)] + ["file:///tmp/a.txt"]
    assert bridge.loadDroppedSnapshotFiles(urls) is True
    assert len(calls[0][0]) == 20  # 封顶 20，文本不认
    assert calls[0][1] is True  # 干跑
    assert started == [True]
    assert bridge.loadDroppedSnapshotFiles(["file:///tmp/a.txt"]) is False
    assert bridge.loadDroppedSnapshotFiles("nope") is False


def test_bridge_drop_snapshot_files_in_flight_rejected():
    calls = []
    adapter = SimpleNamespace(
        snapshot_import_in_flight=True,
        importSnapshots=lambda p, d=False: calls.append((p, d)),
    )
    bridge, started = _bridge(adapter)
    assert bridge.loadDroppedSnapshotFiles(["file:///tmp/a.json"]) is False
    assert calls == [] and started == []


def test_bridge_import_snapshots_from_validation():
    calls = []
    adapter = SimpleNamespace(
        snapshot_import_in_flight=False,
        importSnapshots=lambda p, d=False: calls.append((list(p), d)),
    )
    bridge, _started = _bridge(adapter)
    assert bridge.importCharStatsSnapshotsFrom(["/tmp/a.json", "", 42]) is True
    assert calls == [(["/tmp/a.json"], False)]
    assert bridge.importCharStatsSnapshotsFrom([]) is False
    assert bridge.importCharStatsSnapshotsFrom("nope") is False


def test_qml_batch_wiring():
    drop = _read("src/qml/shell/MainDropImport.qml")
    assert "appBridge.loadDroppedSnapshotFiles(urls)" in drop
    assert "function onCharStatsSyncBatchImported(data)" in drop
    assert '"snapshot": 20' in drop
    # 旧桥接回落单份槽保留
    assert "appBridge.loadDroppedSnapshotFile(urls[0])" in drop

    section = _read("src/qml/settings/CharStatsSyncSection.qml")
    assert "property var pendingSnapshotImportPaths: []" in section
    assert "function onCharStatsSyncBatchImported(data)" in section
    assert "appBridge.importCharStatsSnapshotsFrom(" in section
    assert "root._addPendingSnapshotPath(itemPath)" in section
    assert "root._removePendingSnapshotPath(itemPath)" in section

    area = _read("src/qml/upload/UploadDropArea.qml")
    assert "snapshot: 20" in area
    assert "将预览 %1 个快照" in area


def test_adr_860_exists():
    adr = ROOT / "docs/decisions/860-snapshot-batch-import.md"
    assert adr.exists()
    text = adr.read_text(encoding="utf-8")
    assert "ADR-860" in text
