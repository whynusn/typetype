"""UpdateAdapter 测试（ADR-014 Wave 2 Lane F）。

不发起真实网络、不真实替换目录：UpdateChecker 全程 mock，
安装步骤（解压/updater 调用）monkeypatch 为 no-op。

接口约定与 Lane E（update_checker.py）对齐：
- check_for_update() -> UpdateInfo | None（含 version / assets）
- download(url, sha256, dest) -> bool
- build_download_candidates(tag, asset, mirrors) -> list[str]
"""

import io
import os
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

import pytest
from unittest.mock import MagicMock, patch

import importlib.metadata

import src.backend.version as version_mod
from src.backend.presentation.adapters.update_adapter import (
    UpdateAdapter,
    _PLATFORM_ASSETS,
    _resolve_app_version,
)
from src.backend.workers.update_worker import UpdateWorker


class DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


def _build_adapter(mirrors=None):
    checker = MagicMock()
    config = MagicMock()
    config.update.mirrors = mirrors or []
    config.update.check_interval_hours = 24
    adapter = UpdateAdapter(update_checker=checker, runtime_config=config)
    adapter._thread_pool = DummyThreadPool()
    return adapter, checker


def _current_asset_name() -> str:
    """返回当前测试平台对应的资产名，避免用例在 Win/macOS 上误用 Linux 资产名。"""
    for prefix, asset in _PLATFORM_ASSETS.items():
        if sys.platform.startswith(prefix):
            return asset
    raise AssertionError(f"unexpected platform: {sys.platform}")


@pytest.fixture(autouse=True)
def _reset_throttle():
    UpdateWorker.last_check_at = 0.0
    yield
    UpdateWorker.last_check_at = 0.0


# ---------------------------------------------------------------------------
# 检查：check_now / start_auto_check
# ---------------------------------------------------------------------------


def test_check_now_with_new_version_emits_signal():
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    info = MagicMock()
    info.version = "1.2.3"
    checker.check_for_update.return_value = info

    adapter.check_now()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert results == [(True, "1.2.3", "")]
    assert adapter.available_version == "1.2.3"


def test_check_now_no_update_emits_not_available():
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    checker.check_for_update.return_value = None

    adapter.check_now()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert results == [(False, "", "")]
    assert adapter.available_version == ""


def test_check_now_error_propagates_to_ui():
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    checker.check_for_update.side_effect = RuntimeError("网络不可用")

    adapter.check_now()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert results == [(False, "", "网络不可用")]


def test_auto_check_error_is_silent():
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    checker.check_for_update.side_effect = RuntimeError("网络不可用")

    adapter.start_auto_check()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    # 自动检查失败静默：error 为空串
    assert results == [(False, "", "")]


def test_auto_check_throttled_skips():
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    checker.check_for_update.return_value = None
    # 置最近检查时间为「现在」，未满间隔应跳过
    UpdateWorker.last_check_at = time.monotonic()

    adapter.start_auto_check()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    checker.check_for_update.assert_not_called()
    assert results == [(False, "", "")]


# ---------------------------------------------------------------------------
# 下载与安装：镜像 fallback / sha256 丢弃 / 平台无资产
# ---------------------------------------------------------------------------


def _mock_install_steps(adapter):
    """mock 安装步骤（不真实解压/替换目录）。"""
    adapter._install_dir = MagicMock(return_value="/tmp/typetype-install")
    adapter._extract_archive = MagicMock()
    adapter._run_updater = MagicMock()


def _run_install(adapter, checker, version="2.0.0"):
    _mock_install_steps(adapter)
    info = MagicMock()
    info.version = version
    info.assets = [{"name": _current_asset_name(), "url": "x", "sha256": "aa" * 32}]
    checker.check_for_update.return_value = info
    adapter._do_download_and_install(version)


def test_mirror_fallback_when_first_source_fails():
    adapter, checker = _build_adapter()
    # 直链抛异常（首源失败）→ 换镜像
    checker.download.side_effect = [RuntimeError("download failed"), True]
    checker.build_download_candidates.return_value = [
        "https://github.com/.../direct",
        "https://mirror.example.com/typetype",
    ]

    _run_install(adapter, checker)

    urls = [call.args[0] for call in checker.download.call_args_list]
    assert urls == [
        "https://github.com/.../direct",
        "https://mirror.example.com/typetype",
    ]
    adapter._run_updater.assert_called_once()


def test_sha256_failure_discards_and_tries_next():
    adapter, checker = _build_adapter()
    # 首源 sha256 校验失败（返回 False）→ 丢弃换下一个
    checker.download.side_effect = [False, True]
    checker.build_download_candidates.return_value = [
        "https://a.example/typetype-linux-amd64.tar.gz",
        "https://b.example/typetype-linux-amd64.tar.gz",
    ]

    _run_install(adapter, checker)

    urls = [call.args[0] for call in checker.download.call_args_list]
    assert urls == [
        "https://a.example/typetype-linux-amd64.tar.gz",
        "https://b.example/typetype-linux-amd64.tar.gz",
    ]


def test_all_sources_fail_raises():
    adapter, checker = _build_adapter()
    checker.download.return_value = False
    checker.build_download_candidates.return_value = [
        "https://a.example/x",
        "https://b.example/x",
    ]

    with pytest.raises(RuntimeError, match="所有下载源均失败"):
        _run_install(adapter, checker)


def test_platform_without_asset_raises(monkeypatch):
    adapter, checker = _build_adapter()
    monkeypatch.setattr(sys, "platform", "freebsd")
    with pytest.raises(RuntimeError, match="当前平台暂无可更新产物"):
        adapter._do_download_and_install("2.0.0")


def test_platform_asset_mapping():
    assert _PLATFORM_ASSETS["linux"] == "typetype-linux-amd64.tar.gz"
    assert _PLATFORM_ASSETS["win32"] == "typetype-windows-amd64.zip"
    assert _PLATFORM_ASSETS["darwin"] == "typetype-macos.zip"


def test_sha256_read_from_update_info_assets():
    adapter, checker = _build_adapter()
    asset_name = _current_asset_name()
    info = MagicMock()
    info.version = "2.0.0"
    info.assets = [{"name": asset_name, "sha256": "de" * 32}]
    checker.check_for_update.return_value = info

    sha = adapter._asset_sha256("2.0.0", asset_name)

    assert sha == "de" * 32


def test_download_rejects_manifest_for_different_requested_version():
    adapter, checker = _build_adapter()
    info = MagicMock()
    info.version = "2.0.1"
    info.assets = [{"name": _current_asset_name(), "sha256": "aa" * 32}]
    checker.check_for_update.return_value = info

    with pytest.raises(RuntimeError, match="没有可验证的资产 sha256"):
        adapter._do_download_and_install("2.0.0")
    checker.download.assert_not_called()


def test_mirrors_passed_to_build_candidates():
    adapter, checker = _build_adapter(mirrors=["https://m1.example"])
    checker.build_download_candidates.return_value = ["https://direct/x"]
    checker.check_for_update.return_value.assets = []
    checker.download.return_value = True

    _run_install(adapter, checker)

    checker.build_download_candidates.assert_called_once_with(
        "2.0.0",
        _current_asset_name(),
        ["https://m1.example"],
    )


def test_empty_mirrors_pass_none_to_use_builtin_defaults():
    adapter, checker = _build_adapter()  # mirrors 为空
    checker.build_download_candidates.return_value = ["https://direct/x"]
    checker.check_for_update.return_value.assets = []
    checker.download.return_value = True

    _run_install(adapter, checker)

    checker.build_download_candidates.assert_called_once_with(
        "2.0.0", _current_asset_name(), None
    )


def test_download_progress_emits_percent():
    adapter, checker = _build_adapter()
    percents = []
    adapter.downloadProgress.connect(percents.append)

    adapter._on_progress(50, 200)

    assert percents == [25]


def test_dismiss_clears_state():
    adapter, checker = _build_adapter()
    adapter._available_version = "9.9.9"
    statuses = []
    adapter.statusChanged.connect(statuses.append)

    adapter.dismiss()

    assert adapter.available_version == ""
    assert statuses == [""]


def test_zip_path_traversal_is_rejected(tmp_path):
    archive = tmp_path / "malicious.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../outside.txt", "owned")

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._extract_archive(archive, tmp_path / "stage")
    assert not (tmp_path / "outside.txt").exists()


def test_tar_symlink_is_rejected(tmp_path):
    archive = tmp_path / "malicious.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        link = tarfile.TarInfo("link")
        link.type = tarfile.SYMTYPE
        link.linkname = "/tmp/outside"
        tf.addfile(link)

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="特殊文件"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_archive_windows_drive_path_is_rejected(tmp_path):
    stage = (tmp_path / "stage").resolve()
    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._validate_archive_member("C:\\outside.txt", stage)


# ---------------------------------------------------------------------------
# ADR-523: 下载编排侧目标测试收口（UpdateAdapter 侧调用方循环与安装编排）
# 生产代码一字未动；以下测试锁定 _info_for_version 缓存语义、
# _download_with_fallback 重试编排、_do_download_and_install 状态序列、
# _on_progress 回调形态、解压安全边界、updater 调用与版本解析回退。
# ---------------------------------------------------------------------------


def _build_adapter_with(checker, mirrors=None):
    """用给定 checker（非 MagicMock）构造 adapter，用于进度探测等形态测试。"""
    config = MagicMock()
    config.update.mirrors = mirrors or []
    config.update.check_interval_hours = 24
    adapter = UpdateAdapter(update_checker=checker, runtime_config=config)
    adapter._thread_pool = DummyThreadPool()
    return adapter


def _info(version, asset_name=None, sha256=None):
    info = MagicMock()
    info.version = version
    if asset_name is None:
        info.assets = []
    else:
        info.assets = [{"name": asset_name, "sha256": sha256}]
    return info


def _run_install_with_statuses(adapter, checker, version="2.0.0"):
    """跑 _do_download_and_install 并返回 statusChanged 序列。"""
    statuses = []
    adapter.statusChanged.connect(statuses.append)
    _run_install(adapter, checker, version)
    return statuses


# --- _version_key / _info_for_version ---------------------------------------


def test_version_key_normalizes():
    assert UpdateAdapter._version_key("v2.0.0") == "2.0.0"
    assert UpdateAdapter._version_key(" V2.0.0 ") == "2.0.0"
    assert UpdateAdapter._version_key("2.0.0") == "2.0.0"
    assert UpdateAdapter._version_key("") == ""
    assert UpdateAdapter._version_key(None) == ""


def test_info_for_version_cached_match_skips_recheck():
    adapter, checker = _build_adapter()
    info = _info("2.0.0")
    adapter._available_info = info

    assert adapter._info_for_version("v2.0.0") is info
    checker.check_for_update.assert_not_called()


def test_info_for_version_cached_mismatch_rechecks_and_updates():
    adapter, checker = _build_adapter()
    old = _info("2.0.1")
    new = _info("2.0.0")
    adapter._available_info = old
    checker.check_for_update.return_value = new

    assert adapter._info_for_version("2.0.0") is new
    assert adapter._available_info is new
    checker.check_for_update.assert_called_once()


def test_info_for_version_no_cache_calls_checker():
    adapter, checker = _build_adapter()
    info = _info("2.0.0")
    checker.check_for_update.return_value = info

    assert adapter._info_for_version("2.0.0") is info
    assert adapter._available_info is info


def test_info_for_version_recheck_returns_none():
    adapter, checker = _build_adapter()
    checker.check_for_update.return_value = None

    assert adapter._info_for_version("2.0.0") is None


def test_info_for_version_recheck_mismatch_returns_none():
    adapter, checker = _build_adapter()
    checker.check_for_update.return_value = _info("2.0.1")

    assert adapter._info_for_version("2.0.0") is None
    checker.check_for_update.assert_called_once()


def test_info_for_version_recheck_exception_returns_none():
    adapter, checker = _build_adapter()
    checker.check_for_update.side_effect = RuntimeError("boom")

    assert adapter._info_for_version("2.0.0") is None


def test_info_for_version_blank_version_returns_none_without_check():
    adapter, checker = _build_adapter()

    assert adapter._info_for_version("  ") is None
    checker.check_for_update.assert_not_called()


# --- _asset_sha256 ----------------------------------------------------------


def test_asset_sha256_no_info_returns_empty():
    adapter, checker = _build_adapter()
    checker.check_for_update.return_value = None

    assert adapter._asset_sha256("2.0.0", _current_asset_name()) == ""


def test_asset_sha256_assets_none_returns_empty():
    adapter, checker = _build_adapter()
    info = _info("2.0.0")
    info.assets = None
    checker.check_for_update.return_value = info

    assert adapter._asset_sha256("2.0.0", _current_asset_name()) == ""


def test_asset_sha256_name_mismatch_returns_empty():
    adapter, checker = _build_adapter()
    checker.check_for_update.return_value = _info(
        "2.0.0", asset_name="other.bin", sha256="ff" * 32
    )

    assert adapter._asset_sha256("2.0.0", _current_asset_name()) == ""


def test_asset_sha256_missing_key_returns_empty():
    adapter, checker = _build_adapter()
    info = MagicMock()
    info.version = "2.0.0"
    info.assets = [{"name": _current_asset_name()}]
    checker.check_for_update.return_value = info

    assert adapter._asset_sha256("2.0.0", _current_asset_name()) == ""


# --- _build_candidates / _mirrors -------------------------------------------


def test_build_candidates_none_returns_empty():
    adapter, checker = _build_adapter()
    checker.build_download_candidates.return_value = None

    assert adapter._build_candidates("2.0.0", "x.tar.gz") == []


def test_build_candidates_filters_falsy_and_coerces():
    adapter, checker = _build_adapter()
    checker.build_download_candidates.return_value = [
        None,
        "",
        "https://a.example/x",
        123,
    ]

    assert adapter._build_candidates("2.0.0", "x.tar.gz") == [
        "https://a.example/x",
        "123",
    ]


def test_build_candidates_without_config_passes_none():
    checker = MagicMock()
    adapter = UpdateAdapter(update_checker=checker, runtime_config=None)
    adapter._thread_pool = DummyThreadPool()
    checker.build_download_candidates.return_value = ["https://a.example/x"]

    assert adapter._build_candidates("2.0.0", "x.tar.gz") == ["https://a.example/x"]
    checker.build_download_candidates.assert_called_once_with("2.0.0", "x.tar.gz", None)


# --- _download_with_fallback / _download ------------------------------------


def test_download_with_fallback_tries_each_source_in_order(tmp_path):
    adapter, checker = _build_adapter()
    checker.download.side_effect = [RuntimeError("boom"), False, True]
    dest = tmp_path / "pkg.tar.gz"

    result = adapter._download_with_fallback(
        ["https://a.example/x", "https://b.example/x", "https://c.example/x"],
        "aa" * 32,
        dest,
    )

    assert result == dest
    assert [call.args[0] for call in checker.download.call_args_list] == [
        "https://a.example/x",
        "https://b.example/x",
        "https://c.example/x",
    ]


def test_download_with_fallback_empty_urls_raises(tmp_path):
    adapter, _ = _build_adapter()

    with pytest.raises(RuntimeError, match="所有下载源均失败"):
        adapter._download_with_fallback([], "aa" * 32, tmp_path / "x")


def test_download_with_fallback_all_raise(tmp_path):
    adapter, checker = _build_adapter()
    checker.download.side_effect = RuntimeError("boom")

    with pytest.raises(RuntimeError, match="所有下载源均失败"):
        adapter._download_with_fallback(
            ["https://a.example/x", "https://b.example/x"], "aa" * 32, tmp_path / "x"
        )
    assert checker.download.call_count == 2


class _CheckerWithProgress:
    def __init__(self):
        self.calls = []

    def download(self, url, sha256, dest, on_progress=None):
        self.calls.append((url, sha256, dest, on_progress))
        return True


class _CheckerWithoutProgress:
    def __init__(self):
        self.calls = []

    def download(self, url, sha256, dest):
        self.calls.append((url, sha256, dest))
        return True


class _CheckerUninspectable:
    download = print


def test_download_passes_on_progress_when_supported(tmp_path):
    checker = _CheckerWithProgress()
    adapter = _build_adapter_with(checker)

    assert adapter._download_supports_progress is True
    dest = tmp_path / "x"
    assert adapter._download("https://a.example/x", "aa" * 32, dest) is True
    url, sha, got_dest, callback = checker.calls[0]
    assert url == "https://a.example/x"
    assert sha == "aa" * 32
    assert got_dest == dest
    assert callback == adapter._on_progress


def test_download_without_progress_param_called_positionally(tmp_path):
    checker = _CheckerWithoutProgress()
    adapter = _build_adapter_with(checker)

    assert adapter._download_supports_progress is False
    dest = tmp_path / "x"
    assert adapter._download("https://a.example/x", "aa" * 32, dest) is True
    assert checker.calls == [("https://a.example/x", "aa" * 32, dest)]


def test_probe_progress_support_false_when_signature_unavailable():
    adapter = _build_adapter_with(_CheckerUninspectable())

    assert adapter._download_supports_progress is False


# --- _do_download_and_install 编排 ------------------------------------------


def test_do_download_no_sha256_raises():
    adapter, checker = _build_adapter()
    _mock_install_steps(adapter)
    checker.check_for_update.return_value = _info("2.0.0")

    with pytest.raises(RuntimeError, match="没有可验证的资产 sha256"):
        adapter._do_download_and_install("2.0.0")
    checker.download.assert_not_called()


def test_do_download_no_candidates_raises():
    adapter, checker = _build_adapter()
    _mock_install_steps(adapter)
    checker.check_for_update.return_value = _info(
        "2.0.0", asset_name=_current_asset_name(), sha256="aa" * 32
    )
    checker.build_download_candidates.return_value = []

    with pytest.raises(RuntimeError, match="无可用的下载源"):
        adapter._do_download_and_install("2.0.0")
    checker.download.assert_not_called()


def test_do_download_emits_extracting_installing_done():
    adapter, checker = _build_adapter()
    checker.build_download_candidates.return_value = ["https://a.example/x"]
    checker.download.return_value = True

    assert _run_install_with_statuses(adapter, checker) == [
        "extracting",
        "installing",
        "done",
    ]


def test_do_download_all_fail_emits_no_later_status():
    adapter, checker = _build_adapter()
    statuses = []
    adapter.statusChanged.connect(statuses.append)
    checker.build_download_candidates.return_value = ["https://a.example/x"]
    checker.download.return_value = False

    with pytest.raises(RuntimeError, match="所有下载源均失败"):
        _run_install(adapter, checker)
    assert statuses == []


def test_download_and_install_worker_emits_full_status_sequence():
    adapter, checker = _build_adapter()
    statuses = []
    adapter.statusChanged.connect(statuses.append)
    _mock_install_steps(adapter)
    checker.check_for_update.return_value = _info(
        "2.0.0", asset_name=_current_asset_name(), sha256="aa" * 32
    )
    checker.build_download_candidates.return_value = ["https://a.example/x"]
    checker.download.return_value = True

    adapter.download_and_install("2.0.0")
    assert statuses == ["downloading"]
    assert adapter._downloading is True

    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert statuses == ["downloading", "extracting", "installing", "done"]
    assert adapter._downloading is False


def test_download_and_install_worker_failure_emits_error_status():
    adapter, checker = _build_adapter()
    statuses = []
    adapter.statusChanged.connect(statuses.append)
    _mock_install_steps(adapter)
    checker.check_for_update.return_value = _info(
        "2.0.0", asset_name=_current_asset_name(), sha256="aa" * 32
    )
    checker.build_download_candidates.return_value = ["https://a.example/x"]
    checker.download.return_value = False

    adapter.download_and_install("2.0.0")
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert statuses == [
        "downloading",
        "error:下载更新失败：所有下载源均失败",
    ]
    assert adapter._downloading is False


def test_download_and_install_skipped_when_already_downloading():
    adapter, checker = _build_adapter()
    statuses = []
    adapter.statusChanged.connect(statuses.append)
    adapter._downloading = True

    adapter.download_and_install("2.0.0")

    assert adapter._thread_pool.started_workers == []
    assert statuses == []


def test_on_download_error_emits_error_status():
    adapter, _ = _build_adapter()
    statuses = []
    adapter.statusChanged.connect(statuses.append)

    adapter._on_download_error("网络断开")

    assert statuses == ["error:网络断开"]


def test_on_download_worker_finished_resets_flag():
    adapter, _ = _build_adapter()
    adapter._downloading = True

    adapter._on_download_worker_finished()

    assert adapter._downloading is False


# --- _on_progress -----------------------------------------------------------


def _progress_adapter():
    adapter, _ = _build_adapter()
    percents = []
    adapter.downloadProgress.connect(percents.append)
    return adapter, percents


@pytest.mark.parametrize(
    "args,expected",
    [
        ((50,), [50]),
        ((50, 200), [25]),
        ((1, 3), [33]),
        ((50, 0), [50]),
        ((), [0]),
        (("x",), [0]),
        ((150,), [100]),
        ((-20,), [0]),
        ((150, 100), [100]),
    ],
)
def test_on_progress_forms_and_clamping(args, expected):
    adapter, percents = _progress_adapter()

    adapter._on_progress(*args)

    assert percents == expected


# --- _extract_archive / _validate_archive_member ----------------------------


def _tar_with_member(archive, name, data=b"hello", type=tarfile.REGTYPE):
    with tarfile.open(archive, "w:gz") as tf:
        info = tarfile.TarInfo(name)
        info.type = type
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))


def test_extract_tar_gz_happy_path(tmp_path):
    archive = tmp_path / "ok.tar.gz"
    _tar_with_member(archive, "a/b.txt", b"hello")
    stage = tmp_path / "stage"

    adapter, _ = _build_adapter()
    adapter._extract_archive(archive, stage)

    assert (stage / "a" / "b.txt").read_bytes() == b"hello"


def test_extract_zip_happy_path(tmp_path):
    archive = tmp_path / "ok.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("a/b.txt", "hello")
    stage = tmp_path / "stage"

    adapter, _ = _build_adapter()
    adapter._extract_archive(archive, stage)

    assert (stage / "a" / "b.txt").read_text(encoding="utf-8") == "hello"


def test_extract_zip_symlink_is_rejected(tmp_path):
    archive = tmp_path / "link.zip"
    info = zipfile.ZipInfo("link")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(info, "/tmp/outside")

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="不允许的符号链接"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_extract_tar_hardlink_is_rejected(tmp_path):
    archive = tmp_path / "hard.tar.gz"
    _tar_with_member(archive, "hard", b"", type=tarfile.LNKTYPE)

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="特殊文件"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_extract_tar_dev_file_is_rejected(tmp_path):
    archive = tmp_path / "dev.tar.gz"
    _tar_with_member(archive, "dev", b"", type=tarfile.CHRTYPE)

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="特殊文件"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_extract_tar_traversal_is_rejected(tmp_path):
    archive = tmp_path / "trav.tar.gz"
    _tar_with_member(archive, "../evil.txt")

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._extract_archive(archive, tmp_path / "stage")
    assert not (tmp_path / "evil.txt").exists()


def test_extract_tar_absolute_path_is_rejected(tmp_path):
    archive = tmp_path / "abs.tar.gz"
    _tar_with_member(archive, "/abs.txt")

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_extract_zip_absolute_path_is_rejected(tmp_path):
    archive = tmp_path / "abs.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("/abs.txt", "x")

    adapter, _ = _build_adapter()
    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._extract_archive(archive, tmp_path / "stage")


def test_validate_archive_member_nul_path_rejected(tmp_path):
    adapter, _ = _build_adapter()
    stage = (tmp_path / "stage").resolve()

    with pytest.raises(RuntimeError, match="非法路径"):
        adapter._validate_archive_member("a\x00b", stage)


def test_validate_archive_member_dotdot_segment_rejected(tmp_path):
    adapter, _ = _build_adapter()
    stage = (tmp_path / "stage").resolve()

    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._validate_archive_member("a/../b.txt", stage)


def test_validate_archive_member_backslash_traversal_rejected(tmp_path):
    adapter, _ = _build_adapter()
    stage = (tmp_path / "stage").resolve()

    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._validate_archive_member("..\\evil.txt", stage)


def test_validate_archive_member_drive_path_rejected(tmp_path):
    adapter, _ = _build_adapter()
    stage = (tmp_path / "stage").resolve()

    with pytest.raises(RuntimeError, match="归档路径越界"):
        adapter._validate_archive_member("C:evil.txt", stage)


def test_validate_archive_member_nested_ok(tmp_path):
    adapter, _ = _build_adapter()
    stage = (tmp_path / "stage").resolve()

    adapter._validate_archive_member("dir/file.txt", stage)
    adapter._validate_archive_member("a//b.txt", stage)


# --- _install_dir / _updater_script_path / _run_updater ----------------------


def test_install_dir_non_frozen_uses_argv(monkeypatch):
    adapter, _ = _build_adapter()
    monkeypatch.setattr(sys, "argv", ["/some/dir/typetype"])

    assert adapter._install_dir() == Path("/some/dir").resolve()


def test_install_dir_frozen_uses_executable_parent(monkeypatch):
    adapter, _ = _build_adapter()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/tt/typetype")

    assert adapter._install_dir() == Path("/opt/tt").resolve()


def test_install_dir_frozen_darwin_returns_app_bundle(monkeypatch):
    adapter, _ = _build_adapter()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        sys, "executable", "/Applications/Typetype.app/Contents/MacOS/typetype"
    )

    assert adapter._install_dir() == Path("/Applications/Typetype.app").resolve()


def test_updater_script_path_non_frozen_returns_repo_script(monkeypatch):
    # .sh 是 POSIX 口径；Windows 真机走 .bat（win32 用例覆盖）
    monkeypatch.setattr(sys, "platform", "linux")
    adapter, _ = _build_adapter()
    repo_root = Path(__file__).resolve().parent.parent

    assert (
        adapter._updater_script_path()
        == repo_root / "resources" / "updater" / "updater.sh"
    )


def test_updater_script_path_frozen_finds_executable_dir_script(tmp_path, monkeypatch):
    adapter, _ = _build_adapter()
    exe_dir = tmp_path / "bin"
    script = exe_dir / "resources" / "updater" / "updater.sh"
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/bash\n", encoding="utf-8")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "typetype"))

    assert adapter._updater_script_path() == script


def test_updater_script_path_win32_uses_bat(monkeypatch):
    adapter, _ = _build_adapter()
    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(sys, "platform", "win32")

    assert (
        adapter._updater_script_path()
        == repo_root / "resources" / "updater" / "updater.bat"
    )


def test_run_updater_missing_script_raises(tmp_path):
    adapter, _ = _build_adapter()
    adapter._updater_script_path = lambda: tmp_path / "nope.sh"

    with pytest.raises(FileNotFoundError, match="更新器脚本不存在"):
        adapter._run_updater(Path("/opt/tt"), tmp_path / "stage")


def test_run_updater_copies_script_and_detaches_bash(tmp_path, monkeypatch):
    # 钉 POSIX 平台：不钉时 Windows CI 走 cmd 分支、断言 /bin/bash 必红
    # （ADR-739；win32 分支由 test_run_updater_win32_uses_cmd 覆盖）。
    monkeypatch.setattr(sys, "platform", "linux")
    adapter, _ = _build_adapter()
    script = tmp_path / "updater.sh"
    script.write_text("#!/bin/bash\necho hi\n", encoding="utf-8")
    adapter._updater_script_path = lambda: script
    calls = []

    def _fake_popen(args, **kwargs):
        calls.append((args, kwargs))
        return MagicMock()

    with patch.object(subprocess, "Popen", _fake_popen):
        adapter._run_updater(Path("/opt/tt"), tmp_path / "stage")

    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[0] == "/bin/bash"
    runtime_script = Path(args[1])
    assert runtime_script.parent.name.startswith("typetype-updater-")
    assert runtime_script.name == "updater.sh"
    assert runtime_script.read_text(encoding="utf-8") == "#!/bin/bash\necho hi\n"
    assert args[2] == str(Path("/opt/tt"))
    assert args[3] == str(tmp_path / "stage")
    assert kwargs["start_new_session"] is True
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL


def test_run_updater_copy_failure_raises(tmp_path):
    adapter, _ = _build_adapter()
    script = tmp_path / "updater.sh"
    script.write_text("#!/bin/bash\n", encoding="utf-8")
    adapter._updater_script_path = lambda: script

    with patch.object(__import__("shutil"), "copy2", side_effect=OSError("disk full")):
        with pytest.raises(RuntimeError, match="复制更新器失败"):
            adapter._run_updater(Path("/opt/tt"), tmp_path / "stage")


def test_run_updater_win32_uses_cmd(monkeypatch, tmp_path):
    adapter, _ = _build_adapter()
    script = tmp_path / "updater.bat"
    script.write_text("@echo off\n", encoding="utf-8")
    adapter._updater_script_path = lambda: script
    monkeypatch.setattr(sys, "platform", "win32")
    calls = []

    def _fake_popen(args, **kwargs):
        calls.append((args, kwargs))
        return MagicMock()

    with patch.object(subprocess, "Popen", _fake_popen):
        adapter._run_updater(Path("C:\\typetype"), tmp_path / "stage")

    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[0] == os.environ.get("COMSPEC", "cmd.exe")
    assert args[1] == "/d"
    assert args[2] == "/c"
    assert args[3].startswith('call "')
    assert '"C:\\typetype"' in args[3]
    assert str(tmp_path / "stage") in args[3]
    # 真 Windows 上 DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP
    # 常量存在（520），非 Windows getattr 缺省 0（ADR-894）
    assert kwargs["creationflags"] == getattr(
        subprocess, "DETACHED_PROCESS", 0
    ) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL


# --- _resolve_app_version / 检查流收尾 ---------------------------------------


def test_current_version_matches_app_version():
    adapter, _ = _build_adapter()

    assert adapter.current_version == "0.4.5"


def test_resolve_app_version_prefers_app_version():
    assert _resolve_app_version() == "0.4.5"


def test_resolve_app_version_falls_back_to_package_metadata(monkeypatch):
    monkeypatch.setattr(version_mod, "APP_VERSION", "")
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "9.9.9")

    assert _resolve_app_version() == "9.9.9"


def test_resolve_app_version_defaults_when_all_fail(monkeypatch):
    monkeypatch.setattr(version_mod, "APP_VERSION", "")

    def _boom(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", _boom)

    assert _resolve_app_version() == "0.1.0"


def test_check_now_skipped_when_already_checking():
    adapter, checker = _build_adapter()
    adapter._checking = True

    adapter.check_now()

    assert adapter._thread_pool.started_workers == []


def test_start_auto_check_skipped_when_already_checking():
    adapter, checker = _build_adapter()
    adapter._checking = True

    adapter.start_auto_check()

    assert adapter._thread_pool.started_workers == []


def test_on_check_finished_not_available_clears_info():
    adapter, checker = _build_adapter()
    adapter._available_info = _info("2.0.0")

    adapter._on_check_finished(False, "", "")

    assert adapter._available_info is None
    assert adapter.available_version == ""


def test_check_worker_finished_resets_checking_flag():
    adapter, checker = _build_adapter()
    checker.check_for_update.return_value = None

    adapter.check_now()
    assert adapter._checking is True
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    assert adapter._checking is False


def test_start_check_without_config_defaults_to_24h():
    checker = MagicMock()
    adapter = UpdateAdapter(update_checker=checker, runtime_config=None)
    adapter._thread_pool = DummyThreadPool()

    adapter.start_auto_check()

    worker = adapter._thread_pool.started_workers[0]
    assert worker._check_interval_hours == 24
