"""ADR-545：src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口。

接 ADR-544 已知局限点名的下一处缺口（`hidden_files/coverage_adr544_src.txt`）：
snapshot_catalog_service.py 93%、typing_service.py 90%、
ai_text_adapter.py 92%、update_adapter.py 95%、text_load_coordinator.py 96%。

只加测试锁定语义，生产代码一字不动，QML 一字不动。
"""

from __future__ import annotations

import importlib.metadata
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import src.backend.version as version_mod
from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
    _relative_time,
)
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.ott_sdk.refresh_policy import RefreshPolicy
from src.backend.presentation.adapters.ai_text_adapter import AiTextAdapter
from src.backend.application.usecases.generate_ai_text_usecase import AiTextResult
from src.backend.presentation.adapters.update_adapter import (
    UpdateAdapter,
    _resolve_app_version,
)
from src.backend.presentation.text_load_coordinator import TextLoadCoordinator

DOC = "你好世界这是一个测试文本"


def _drive(service: TypingService) -> None:
    """一段覆盖主路径的会话脚本（与 test_typing_events._drive 同款）。"""
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.set_text_title("测试")
    service.start()
    service.handle_committed_text("你", 1)
    service.handle_committed_text("好", 1)
    service.handle_committed_text("世错", 2)
    service.accumulate_key()
    service.accumulate_key()
    service.accumulate_backspace()
    service.accumulate_correction()
    service.accumulate_time(0.15)
    service.accumulate_time(0.15)
    service.update_peaks()
    service.handle_committed_text("", -1)
    service.record_punct_key(44)
    service.handle_committed_text("，", 1)
    service.snapshot_peaks()
    service.set_cursor_position(5)
    service.set_read_only(True)
    service.stop()


# ======================================================================
# A. snapshot_catalog_service.py（93% → 100%）
# ======================================================================


class _FakeFederation:
    """联邦层契约替身（与 test_snapshot_catalog_service._FakeFederation 同款）。"""

    def __init__(self, entries):
        self._entries = entries
        self.materialize_calls: list[str] = []
        self.failing: set[str] = set()
        self.taken_down: set[str] = set()

    def list_authorities(self):
        seen: list[str] = []
        for e in self._entries:
            a = e.get("_authority", "")
            if a and a not in seen and a not in self.taken_down:
                seen.append(a)
        return seen + [
            a
            for a in sorted(self.failing)
            if a not in seen and a not in self.taken_down
        ]

    def taken_down_authorities(self):
        return set(self.taken_down)

    def materialize(self, authority):
        self.materialize_calls.append(authority)
        if authority in self.failing or authority not in self.list_authorities():
            return None
        return [dict(e) for e in self._entries if e.get("_authority") == authority]

    def authority_repo_urls(self):
        return {
            e.get("_authority", ""): e.get("_repo_url", "")
            for e in self._entries
            if e.get("_authority") and e.get("_authority") not in self.failing
        }

    def authorities_of_repo(self, repo_id):
        return []

    def get_entry(self, authority, entry_id):
        return None


class _FakeStatusStore:
    """源健康状态存储替身：list_all / get / update / remove。"""

    def __init__(self, records=None):
        self._records = dict(records or {})
        self.removed: list[str] = []

    def list_all(self):
        return dict(self._records)

    def get(self, authority):
        return self._records.get(authority, {})

    def update(self, authority, **kw):
        self._records.setdefault(authority, {}).update(kw)

    def remove(self, authority):
        self.removed.append(authority)
        self._records.pop(authority, None)


class _FakeExecutor:
    """异步执行器替身：立即执行提交的任务，并记录提交次数。"""

    def __init__(self):
        self.submitted: list = []

    def submit(self, fn):
        self.submitted.append(fn)
        fn()


def _entry(authority="auth", entry_id="e1", content="hello", **extra):
    entry = {
        "_authority": authority,
        "entry_id": entry_id,
        "content": content,
        "_source_type": "ott-rule",
    }
    entry.update(extra)
    return entry


def _svc(tmp_path, entries, runtime_config=None, status_store=None, executor=None):
    federation = _FakeFederation(entries)
    store = EntrySnapshotStore(tmp_path)
    svc = SnapshotCatalogService(
        federation,
        store,
        runtime_config,
        async_executor=executor,
        status_store=status_store,
    )
    return svc, federation, store


def test_policy_override_wins_over_inferred(tmp_path) -> None:
    """用户覆盖 > 推断：get_source_refresh_override 返回 dict 时直接采用（98 行）。"""
    config = MagicMock()
    config.get_source_refresh_override.return_value = {
        "mode": "interval",
        "interval_seconds": 60,
    }
    svc, _, store = _svc(tmp_path, [_entry()], runtime_config=config)

    svc.refresh_source("auth")

    saved = store.get("auth", "e1")
    assert saved is not None
    assert saved["refresh_policy"] == {"mode": "interval", "interval_seconds": 60}
    assert svc.last_refresh_ok == ["auth"]


def test_list_cached_without_taken_down_method(tmp_path) -> None:
    """联邦替身未实现 taken_down_authorities 时不过滤（167 行）。"""
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry(), 1000.0, RefreshPolicy(), fingerprint="fp")
    svc = SnapshotCatalogService(object(), store, None)

    result = svc.list_cached()

    assert len(result) == 1
    assert result[0]["content"] == "hello"


def test_list_source_statuses_with_store(tmp_path) -> None:
    """配置了状态存储时 list_source_statuses 返回其全部记录（185 行）。"""
    status = _FakeStatusStore({"auth": {"state": "ok"}})
    svc, _, _ = _svc(tmp_path, [], status_store=status)

    assert svc.list_source_statuses() == {"auth": {"state": "ok"}}


def test_purge_dropped_source_removes_status(tmp_path) -> None:
    """掉线源清理同时删快照与删状态（267 行）。"""
    status = _FakeStatusStore({"gone": {"state": "ok"}})
    svc, _, store = _svc(
        tmp_path,
        [_entry(_repo_url="https://example.com/repo")],
        status_store=status,
    )
    store.save(
        _entry("gone", "g1", "old", _repo_url="https://example.com/repo"),
        1000.0,
        RefreshPolicy(),
        fingerprint="fp",
    )

    svc.refresh_and_list_all(force=True)

    assert status.removed == ["gone"]
    assert store.get("gone", "g1") is None
    assert store.get("auth", "e1") is not None


def test_materialize_skips_non_dict_entries(tmp_path) -> None:
    """物化列表含非 dict 条目时跳过、其余照常落盘（320 行）。"""

    class _MixedFederation(_FakeFederation):
        def materialize(self, authority):
            self.materialize_calls.append(authority)
            return ["junk", _entry()]

    store = EntrySnapshotStore(tmp_path)
    svc = SnapshotCatalogService(_MixedFederation([_entry()]), store, None)

    svc.refresh_source("auth")

    assert svc.last_refresh_ok == ["auth"]
    saved = store.get("auth", "e1")
    assert saved is not None and saved["content"] == "hello"


def test_materialize_entry_without_entry_id_skips_live_ids(tmp_path) -> None:
    """无 entry_id 的条目不进 live_ids（323->325 弧），刷新仍成功。"""

    class _NoIdFederation(_FakeFederation):
        def materialize(self, authority):
            self.materialize_calls.append(authority)
            return [
                {
                    "_authority": authority,
                    "content": "no-id",
                    "_source_type": "ott-rule",
                }
            ]

    store = EntrySnapshotStore(tmp_path)
    svc = SnapshotCatalogService(_NoIdFederation([]), store, None)

    svc.refresh_source("auth")

    assert svc.last_refresh_ok == ["auth"]
    assert store.list_all() == []


def test_snapshot_unchanged_without_existing_snapshot(tmp_path) -> None:
    """无旧快照时 _snapshot_unchanged 视为已变（372-377 行）。"""
    svc, _, _ = _svc(tmp_path, [_entry()])

    assert svc._snapshot_unchanged(_entry(), "auth") is False


def test_snapshot_unchanged_with_matching_snapshot(tmp_path) -> None:
    """指纹与归属元数据都相同时 _snapshot_unchanged 视为未变（372-377 行）。"""
    svc, _, _ = _svc(tmp_path, [_entry()])
    svc.refresh_source("auth")

    assert svc._snapshot_unchanged(_entry(), "auth") is True


def test_snapshot_unchanged_with_existing_passed_in(tmp_path) -> None:
    """existing 直接传入时跳过存储补读（372->377 弧）。"""
    svc, _, store = _svc(tmp_path, [_entry()])
    svc.refresh_source("auth")
    existing = store.get("auth", "e1")
    assert existing is not None

    assert svc._snapshot_unchanged(_entry(), "auth", existing=existing) is True


def test_scheduled_tick_uses_async_executor(tmp_path) -> None:
    """配置了 async_executor 时 scheduled_tick 走 submit 而非同步刷新（468 行）。"""
    executor = _FakeExecutor()
    store = MagicMock()
    store.due_for_refresh.return_value = [("auth", "e1")]
    federation = _FakeFederation([_entry()])
    svc = SnapshotCatalogService(federation, store, None, async_executor=executor)

    svc.scheduled_tick(now=1000.0)

    assert len(executor.submitted) == 1
    assert federation.materialize_calls == ["auth"]


def test_relative_time_buckets() -> None:
    """_relative_time 各档位（489 行）。"""
    assert _relative_time(30) == "刚刚"
    assert _relative_time(90) == "1 分钟前"
    assert _relative_time(3600) == "1 小时前"
    assert _relative_time(90000) == "1 天前"


# ======================================================================
# B. typing_service.py（90% → 100%）
# ======================================================================


def test_penalized_speed_provider_exception_returns_false() -> None:
    """罚速开关提供方抛错时按关闭处理（175-176 行）。"""
    service = TypingService(penalized_speed_provider=lambda: 1 / 0)

    assert service._penalized_speed_enabled() is False
    assert service.state.score_data.penalized_speed_enabled is False


def test_sync_penalized_speed_applies_provider() -> None:
    """sync_penalized_speed 把开关同步进当前 score_data（185 行）。"""
    service = TypingService(penalized_speed_provider=lambda: True)

    service.sync_penalized_speed()

    assert service.state.score_data.penalized_speed_enabled is True


def test_score_properties_mirror_state() -> None:
    """成绩读属性逐一透传 score_data / state（220/224/228/232/236/240/244/
    258/262/266/274/278/282 行）。"""
    service = TypingService()
    _drive(service)
    service.set_text_id(7)

    state = service.state
    assert service.type_speed == state.score_data.speed
    assert service.key_stroke == state.score_data.keyStroke
    assert service.code_length == state.score_data.codeLength
    assert service.wrong_num == state.score_data.wrong_char_count
    assert service.backspace_count == state.score_data.backspace_count
    assert service.correction_count == state.score_data.correction_count
    assert service.key_accuracy == state.score_data.keyAccuracy
    assert service.char_num == (f"{state.score_data.char_count}/{state.total_chars}")
    assert service.total_time == state.score_data.time
    assert service.text_id == 7
    assert service.plain_doc == DOC
    assert service.text_title == "测试"
    assert service.peak_speed == state.peak_speed
    assert service.peak_key_stroke == state.peak_key_stroke
    assert service.peak_code_length == state.peak_code_length


def test_typing_progress_zero_when_no_total() -> None:
    """总字数为 0 时进度为 0.0，不做除法（252-253 行）。"""
    service = TypingService()

    assert service.typing_progress == 0.0


def test_typing_progress_divides_char_count() -> None:
    """有总字数时进度 = 已打字数 / 总字数（252-254 行）。"""
    service = TypingService()
    _drive(service)

    assert service.typing_progress == (
        service.state.score_data.char_count / service.state.total_chars
    )


def test_start_twice_does_not_reanchor() -> None:
    """已在运行时 start() 不重锚起点（304->exit 弧）。"""
    calls: list[int] = []

    def _clock() -> float:
        calls.append(1)
        return 100.0 + len(calls)

    service = TypingService(clock=_clock)
    service.start()
    first_run_start = service._run_start
    service.start()

    assert first_run_start == 102.0
    assert service._run_start == 102.0


def test_count_non_punct() -> None:
    """_count_non_punct 只计非标点字符（423 行）。"""
    assert TypingService._count_non_punct("你好，。ab") == 4
    assert TypingService._count_non_punct("，。…") == 0
    assert TypingService._count_non_punct("") == 0


def test_read_only_commit_rejected_with_debug_log(caplog) -> None:
    """只读态拒收迟到提交并记 debug 日志（444 行）。"""
    service = TypingService()
    service.set_read_only(True)

    with caplog.at_level(logging.DEBUG, logger="src.backend.utils.logger"):
        updates, completed = service.handle_committed_text("x", 1)

    assert (updates, completed) == ([], False)
    assert service.rejected_commits == 1
    assert "rejected: read-only" in caplog.text


def test_flush_char_stats_without_service_is_noop() -> None:
    """无字符统计服务时 flush_char_stats 为空操作（454->exit 弧）。"""
    service = TypingService()

    service.flush_char_stats()


def test_flush_char_stats_with_service_flushes() -> None:
    """有字符统计服务时 flush_char_stats 触发异步落盘（454 行）。"""
    char_stats = MagicMock()
    service = TypingService(char_stats_service=char_stats)

    service.flush_char_stats()

    char_stats.flush_async.assert_called_once_with()


def test_capture_slow_chars_without_service_is_noop() -> None:
    """无字符统计服务时 capture_slow_chars 不记事件（463->exit 弧）。"""
    service = TypingService()
    service.set_plain_doc(DOC)
    before = service.events

    service.capture_slow_chars()

    assert service.events == before


def test_capture_slow_chars_records_fastest() -> None:
    """服务提供 get_fastest_char_time 时一并捕获最快字耗时（477-479 行）。"""
    char_stats = MagicMock()
    char_stats.get_slow_entries.return_value = [("慢", 0.8)]
    char_stats.get_fastest_char_time.return_value = 0.42
    service = TypingService(char_stats_service=char_stats)
    service.set_plain_doc(DOC)

    service.capture_slow_chars()

    assert service.state.score_data.slow_chars == [("慢", 0.8)]
    assert service.state.score_data.fastest_char_time == 0.42


def test_capture_slow_chars_without_fastest_getter() -> None:
    """服务无 get_fastest_char_time 时只记慢字、不记最快字（477->479 弧）。"""

    class _NoFastestCharStats:
        def get_slow_entries(self, text, phrase_positions=None):
            return [("慢", 0.8)]

        def flush_async(self):
            pass

    service = TypingService(char_stats_service=_NoFastestCharStats())
    service.set_plain_doc(DOC)

    service.capture_slow_chars()

    assert service.state.score_data.slow_chars == [("慢", 0.8)]
    assert service.state.score_data.fastest_char_time == 0.0


def test_compute_word_typing_rate_debug_log(caplog) -> None:
    """_compute_word_typing_rate 在 debug 开启时记日志（539 行）。"""
    service = TypingService()

    with caplog.at_level(logging.DEBUG, logger="src.backend.utils.logger"):
        rate = service._compute_word_typing_rate()

    assert rate == 0.0
    assert "_compute_word_typing_rate" in caplog.text


# ======================================================================
# C. ai_text_adapter.py（92% → 100%）
# ======================================================================


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


def _build_ai_adapter():
    usecase = MagicMock()
    llm = MagicMock()
    config = MagicMock()
    config.ai.base_url = "https://api.example.com"
    config.ai.model = "test-model"
    config.ai.max_chars = 123
    config.ai.api_format = "openai_chat"
    token_store = MagicMock()
    token_store.get_token.return_value = "test-key"
    adapter = AiTextAdapter(
        usecase=usecase,
        llm_provider=llm,
        runtime_config=config,
        token_store=token_store,
    )
    adapter._thread_pool = _DummyThreadPool()
    return adapter, usecase, llm, config, token_store


def test_ai_config_properties() -> None:
    """配置读属性透传 runtime_config.ai（53/57/65 行）。"""
    adapter, _, _, _, _ = _build_ai_adapter()

    assert adapter.base_url == "https://api.example.com"
    assert adapter.model == "test-model"
    assert adapter.max_chars == 123


def test_on_success_stale_generation_ignored() -> None:
    """过期代际的成功回调直接丢弃，不发信号、不清 loading（106 行）。"""
    adapter, _, _, _, _ = _build_ai_adapter()
    results: list[tuple[str, str]] = []
    adapter.textGenerated.connect(lambda t, title: results.append((t, title)))
    adapter.requestAiText()
    assert adapter.loading is True

    adapter._on_success(AiTextResult(success=True, text="x", title="t"), 999)

    assert results == []
    assert adapter.loading is True


def test_on_finished_stale_generation_ignored() -> None:
    """过期代际的 finished 回调直接丢弃，不清 loading（121 行）。"""
    adapter, _, _, _, _ = _build_ai_adapter()
    adapter.requestAiText()
    assert adapter.loading is True

    adapter._on_finished(999)

    assert adapter.loading is True


def test_update_api_key_failure_returns_false() -> None:
    """保存 token 抛错时 updateApiKey 返回 False（131-132 行）。"""
    adapter, _, _, _, token_store = _build_ai_adapter()
    token_store.save_token.side_effect = OSError("disk full")
    changed: list[bool] = []
    adapter.configChanged.connect(lambda: changed.append(True))

    assert adapter.updateApiKey("new-key") is False
    assert changed == []


# ======================================================================
# D. update_adapter.py（95% → 100%）
# ======================================================================


def _build_update_adapter(mirrors=None):
    checker = MagicMock()
    config = MagicMock()
    config.update.mirrors = mirrors or []
    config.update.check_interval_hours = 24
    adapter = UpdateAdapter(update_checker=checker, runtime_config=config)
    adapter._thread_pool = _DummyThreadPool()
    return adapter, checker


def test_resolve_app_version_import_error_falls_through(monkeypatch) -> None:
    """src.backend.version 导入本身抛 ImportError 时走后备链（67-68 行）。"""
    monkeypatch.setattr(version_mod, "APP_VERSION", "1.2.3")

    def _boom(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", _boom)

    with patch.dict(sys.modules, {"src.backend.version": None}):
        assert _resolve_app_version() == "0.1.0"


def test_probe_progress_support_returns_false_for_unsignable() -> None:
    """download 不可签名时按不支持 on_progress 处理（107-108 行）。"""

    class _UnsignableChecker:
        download = 42

    adapter = UpdateAdapter(
        update_checker=_UnsignableChecker(), runtime_config=MagicMock()
    )

    assert adapter._download_supports_progress is False


def test_auto_check_failure_is_silent() -> None:
    """自动检查失败静默：不向 UI 抛错误文本（162-163 行）。"""
    adapter, _ = _build_update_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    adapter._manual = False

    adapter._on_check_finished(False, "", "boom")

    assert results == [(False, "", "")]


def test_validate_archive_member_rejects_symlinked_stage(tmp_path) -> None:
    """stage 根含符号链接分量时 resolve 后越界，拒绝解压（369-370 行）。"""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        # Windows 无管理员/开发者模式时建 symlink 抛 WinError 1314
        # （ADR-650）：被测的越界拒绝无从触发，跳过而非报红。
        pytest.skip("当前平台不允许创建符号链接")

    with pytest.raises(RuntimeError, match="归档路径越界"):
        UpdateAdapter._validate_archive_member("a.txt", link / "stage")


def test_install_dir_darwin_without_app_bundle(monkeypatch) -> None:
    """macOS frozen 且可执行文件不在 .app 内时回退到可执行文件父目录
    （377->380 弧）。"""
    adapter, _ = _build_update_adapter()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", "/usr/local/bin/typetype")

    assert adapter._install_dir() == Path("/usr/local/bin").resolve()


def test_run_updater_win32_uses_detached_process(monkeypatch, tmp_path) -> None:
    """Windows 后台调用 updater 时用 DETACHED_PROCESS 彻底脱离（404 行）。"""
    adapter, _ = _build_update_adapter()
    script = tmp_path / "updater.bat"
    script.write_text("@echo off\n", encoding="utf-8")
    install_dir = tmp_path / "install"
    install_dir.mkdir()
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix="": str(run_dir))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "DETACHED_PROCESS", 0x8, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    monkeypatch.setattr(adapter, "_updater_script_path", lambda: script)
    calls: list = []

    def _fake_popen(args, **kwargs):
        calls.append((args, kwargs))
        return MagicMock()

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)

    adapter._run_updater(install_dir, stage_dir)

    assert len(calls) == 1
    args, kwargs = calls[0]
    # src 取 COMSPEC（真 Windows 上是 C:\\Windows\\system32\\cmd.exe），
    # 断言须同口径，不能钉字面量（ADR-739）。
    assert args[0] == os.environ.get("COMSPEC", "cmd.exe")
    assert args[1:3] == ["/d", "/c"]
    assert args[3].startswith("call ")
    assert "updater.bat" in args[3]
    assert kwargs["creationflags"] == 0x8 | 0x200
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert (run_dir / "updater.bat").exists()


def test_updater_script_path_skips_duplicate_roots(monkeypatch) -> None:
    """frozen 根目录可执行文件导致 roots 重复时跳过重复项、兜底返回首选路径
    （437 行、440->434 弧、442 行）。"""
    adapter, _ = _build_update_adapter()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/typetype")

    assert (
        adapter._updater_script_path()
        == Path("/resources/updater/updater.sh").resolve()
    )


# ======================================================================
# E. text_load_coordinator.py（96% → 100%）
# ======================================================================


def _make_bridge() -> MagicMock:
    bridge = MagicMock()
    bridge.textIdChanged = MagicMock()
    bridge.windowTitleChanged = MagicMock()
    bridge.exitSliceMode = MagicMock()
    bridge.sliceModeChanged = MagicMock()
    bridge.sliceStatusChanged = MagicMock()
    bridge.textLoaded = MagicMock()
    bridge.trainerSegmentLoaded = MagicMock()
    bridge.localArticleSegmentLoaded = MagicMock()
    bridge.wenlaiSegmentLabelChanged = MagicMock()
    return bridge


def _make_coordinator(with_wenlai=True, with_local_article=True, with_trainer=True):
    typing = MagicMock()
    text_adapter = MagicMock()
    wenlai = MagicMock() if with_wenlai else None
    local_article = MagicMock() if with_local_article else None
    trainer = MagicMock() if with_trainer else None
    coord = TextLoadCoordinator(
        typing_adapter=typing,
        text_adapter=text_adapter,
        wenlai_adapter=wenlai,
        local_article_adapter=local_article,
        trainer_adapter=trainer,
    )
    return coord, typing, text_adapter, wenlai, local_article, trainer


def test_current_request_source_none_and_active() -> None:
    """无活动请求时 current_request_source 为 None，有则返回来源（129 行）。"""
    coord, _, _, _, _, _ = _make_coordinator()

    assert coord.current_request_source is None

    coord.begin_request("local", "article-1", 2, 500)

    assert coord.current_request_source == "local"


def test_complete_and_fail_request_without_active_request() -> None:
    """无活动请求时 complete/fail 均为空操作（155->exit、159->exit 弧）。"""
    coord, _, _, _, _, _ = _make_coordinator()

    coord.complete_request()
    coord.fail_request()

    assert coord.request_state == "idle"
    assert coord.active_request is None


def test_prepare_for_trainer_load_clears_trainer_and_loading_article() -> None:
    """切练单器载文时清掉练单器与正在加载的本地文章（209-211 行）。"""
    coord, _, _, _, local_article, trainer = _make_coordinator()
    local_article.local_article_loading = True
    bridge = _make_bridge()

    coord.prepare_for_trainer_load(bridge)

    trainer.clear_active.assert_called_once_with()
    local_article.clear_active.assert_called_once_with()


def test_prepare_for_trainer_load_without_trainer() -> None:
    """无练单器时切练单器载文跳过练单器清理（209->211 弧）。"""
    coord, _, _, _, local_article, _ = _make_coordinator(with_trainer=False)
    local_article.local_article_loading = True
    bridge = _make_bridge()

    coord.prepare_for_trainer_load(bridge)

    local_article.clear_active.assert_called_once_with()


def test_prepare_for_local_article_load_clears_both() -> None:
    """切本地文章载文时清掉本地文章与练单器（223-225 行）。"""
    coord, _, _, _, local_article, trainer = _make_coordinator()
    bridge = _make_bridge()

    coord.prepare_for_local_article_load(bridge)

    local_article.clear_active.assert_called_once_with()
    trainer.clear_active.assert_called_once_with()


def test_prepare_for_local_article_load_without_local_article() -> None:
    """无本地文章适配器时切本地文章载文跳过其清理（223->225 弧）。"""
    coord, _, _, _, _, trainer = _make_coordinator(with_local_article=False)
    bridge = _make_bridge()

    coord.prepare_for_local_article_load(bridge)

    trainer.clear_active.assert_called_once_with()


def test_standard_text_loaded_clipboard_source_skips_clipboard_write() -> None:
    """剪贴板来源不回写剪贴板（244->252 弧）。"""
    coord, _, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()

    coord.on_standard_text_loaded("你好世界", 0, "剪贴板", bridge)

    bridge._copy_text_to_clipboard.assert_not_called()
    bridge.textLoaded.emit.assert_called_once_with("你好世界", 0, "剪贴板")


def test_standard_text_loaded_empty_content_skips_clipboard_write() -> None:
    """内容为空时发文内容为空串，不写剪贴板（250->252 弧）。"""
    coord, _, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()

    coord.on_standard_text_loaded("", 0, "本地文库", bridge)

    bridge._copy_text_to_clipboard.assert_not_called()
    bridge.textLoaded.emit.assert_called_once_with("", 0, "本地文库")


def test_standard_text_loaded_writes_sender_to_clipboard() -> None:
    """非剪贴板来源正常回写发文格式到剪贴板（244-252 行正向锁定）。"""
    coord, _, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()

    coord.on_standard_text_loaded("你好世界", 0, "本地文库", bridge)

    bridge._copy_text_to_clipboard.assert_called_once()
    sender = bridge._copy_text_to_clipboard.call_args[0][0]
    assert "本地文库" in sender and "你好世界" in sender
    bridge.textLoaded.emit.assert_called_once_with("你好世界", 0, "本地文库")


def test_local_article_segment_loaded_writes_sender_to_clipboard() -> None:
    """本地文章分片载入时回写发文格式到剪贴板（362-364 行）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    payload = {"title": "文", "index": 1, "total": 5, "content": "内容"}

    coord.on_local_article_segment_loaded(payload, bridge)

    bridge._copy_text_to_clipboard.assert_called_once()
    sender = bridge._copy_text_to_clipboard.call_args[0][0]
    assert "文" in sender and "内容" in sender
    bridge.localArticleSegmentLoaded.emit.assert_called_once_with(payload)
    bridge.textLoaded.emit.assert_called_once_with("内容", -1, "文 1/5")


def test_local_article_segment_loaded_empty_content_skips_clipboard_write() -> None:
    """本地文章分片内容为空时发文内容为空串，不写剪贴板（362->364 弧）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    payload = {"title": "文", "index": 1, "total": 5, "content": ""}

    coord.on_local_article_segment_loaded(payload, bridge)

    bridge._copy_text_to_clipboard.assert_not_called()
    bridge.localArticleSegmentLoaded.emit.assert_called_once_with(payload)
    bridge.textLoaded.emit.assert_called_once_with("", -1, "文 1/5")


def test_load_next_slice_ott_backend() -> None:
    """分片下一段走 ott 后端时调 bridge 载入 ott 当前会话段（413 行）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    typing.slice_total = 3
    typing.slice_index = 1
    coord.source_slice_backend = "ott"

    coord.load_next_slice(bridge)

    bridge.loadOttCurrentSessionSegment.assert_called_once_with(2)


def test_load_random_slice_ott_backend() -> None:
    """随机分片走 ott 后端时调 bridge 载入 ott 当前会话段（456 行）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    typing.slice_total = 3
    typing.slice_index = 1
    coord.source_slice_backend = "ott"

    coord.load_random_slice(bridge)

    bridge.loadOttCurrentSessionSegment.assert_called_once()
    assert bridge.loadOttCurrentSessionSegment.call_args[0][0] in (2, 3)


def test_load_prev_slice_ott_backend() -> None:
    """分片上一段走 ott 后端时调 bridge 载入 ott 当前会话段（481-482 行）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    typing.slice_total = 3
    typing.slice_index = 2
    coord.source_slice_backend = "ott"

    coord.load_prev_slice(bridge)

    bridge.loadOttCurrentSessionSegment.assert_called_once_with(1)


def test_handle_slice_retype_ott_backend() -> None:
    """重打当前段走 ott 后端时调 bridge 载入 ott 当前会话段（518 行）。"""
    coord, typing, _, _, _, _ = _make_coordinator()
    bridge = _make_bridge()
    typing.slice_index = 2
    typing.on_fail_action = "retype"
    coord.source_slice_backend = "ott"

    coord.handle_slice_retype(bridge)

    bridge.loadOttCurrentSessionSegment.assert_called_once_with(2)
