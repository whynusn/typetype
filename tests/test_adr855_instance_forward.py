"""单实例转发（ADR-855）。

ADR-854 让命令行/文件管理器带文本文件启动进导入预览，
但 ADR-755 单实例守卫下窗口开着时第二次启动只能明说
退出 1。本轮加文件信箱：第二进程把文件（或无文件 =
请窗口来到前台）投进配置目录 instance-inbox/ 后退出
0，真持锁的主实例轮询消费、按拖放同路进导入预览；
坏/过期/超限请求删掉不执行，投递失败回落旧口径。
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)
from src.backend.utils.single_instance import acquire_instance_lock

ROOT = Path(__file__).resolve().parents[1]


def _inbox_files(config_dir: Path) -> list[Path]:
    inbox = config_dir / "instance-inbox"
    return sorted(inbox.glob("request-*.json")) if inbox.is_dir() else []


# ------------------------------------------------------------------
# 信箱投递/消费
# ------------------------------------------------------------------


def test_post_and_drain_roundtrip(tmp_path):
    target = tmp_path / "a.txt"
    target.write_text("正文\n", encoding="utf-8")
    config = tmp_path / "cfg"
    assert post_instance_request(config, str(target)) is True
    assert len(_inbox_files(config)) == 1
    assert drain_instance_requests(config) == [(str(target.resolve()),)]
    # 消费即删，第二次 drain 为空
    assert _inbox_files(config) == []
    assert drain_instance_requests(config) == []


def test_activate_request_is_none(tmp_path):
    config = tmp_path / "cfg"
    assert post_instance_request(config, None) is True
    assert drain_instance_requests(config) == [None]


def test_relative_path_absolutized_by_poster(tmp_path, monkeypatch):
    target = tmp_path / "rel.txt"
    target.write_text("正文\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "cfg"
    assert post_instance_request(config, "rel.txt") is True
    # 主实例 cwd 与投递方无关：drain 拿到的是绝对路径
    assert drain_instance_requests(config) == [(str(target.resolve()),)]


def test_file_url_passes_through(tmp_path):
    config = tmp_path / "cfg"
    url = "file:///tmp/hello%20world.txt"
    assert post_instance_request(config, url) is True
    assert drain_instance_requests(config) == [(url,)]


def test_post_rejects_bad_input(tmp_path):
    config = tmp_path / "cfg"
    assert post_instance_request(None, None) is False
    assert post_instance_request(config, "") is False
    assert post_instance_request(config, "x" * 9000) is False
    assert _inbox_files(config) == []


def test_drain_order_is_posting_order(tmp_path):
    config = tmp_path / "cfg"
    now = time.time()
    for index, name in enumerate(("a.txt", "b.txt", "c.txt")):
        assert post_instance_request(
            config, str(tmp_path / name), now=now + index * 0.01
        )
    drained = drain_instance_requests(config, now=now + 1)
    assert [Path(p[0]).name for p in drained] == ["a.txt", "b.txt", "c.txt"]


def test_stale_and_future_requests_dropped(tmp_path):
    config = tmp_path / "cfg"
    now = time.time()
    assert post_instance_request(config, "/tmp/old.txt", now=now - 3600)
    assert post_instance_request(config, "/tmp/future.txt", now=now + 3600)
    assert drain_instance_requests(config, now=now) == []
    assert _inbox_files(config) == []


def test_invalid_requests_deleted_not_executed(tmp_path):
    config = tmp_path / "cfg"
    inbox = config / "instance-inbox"
    inbox.mkdir(parents=True)
    now = time.time()
    bad_payloads = [
        "not json",
        json.dumps({"version": 3, "open_files": ["/tmp/a.txt"], "posted_at": now}),
        json.dumps({"version": 1, "open_file": 42, "posted_at": now}),
        json.dumps({"version": 1, "open_file": "", "posted_at": now}),
        json.dumps({"version": 1, "open_file": "x" * 9000, "posted_at": now}),
        json.dumps({"version": 1, "open_file": "/tmp/a.txt"}),
        json.dumps({"version": 1, "open_file": "/tmp/a.txt", "posted_at": True}),
        "x" * (64 * 1024 + 1),
    ]
    for index, payload in enumerate(bad_payloads):
        (inbox / f"request-{index:013d}-1-aaaa.json").write_text(
            payload, encoding="utf-8"
        )
    # 非请求文件不动
    (inbox / "keep.txt").write_text("keep", encoding="utf-8")
    assert drain_instance_requests(config, now=now) == []
    assert _inbox_files(config) == []
    assert (inbox / "keep.txt").exists()


def test_symlink_request_not_followed(tmp_path):
    if sys.platform.startswith("win"):
        return
    config = tmp_path / "cfg"
    inbox = config / "instance-inbox"
    inbox.mkdir(parents=True)
    outside = tmp_path / "outside.json"
    outside.write_text(
        json.dumps({"version": 1, "open_file": "/tmp/a.txt", "posted_at": time.time()}),
        encoding="utf-8",
    )
    try:
        (inbox / "request-0000000000001-1-aaaa.json").symlink_to(outside)
    except (OSError, NotImplementedError):
        return
    assert drain_instance_requests(config) == []
    assert _inbox_files(config) == []
    assert outside.exists()


def test_drain_missing_inbox_is_empty(tmp_path):
    assert drain_instance_requests(tmp_path / "nope") == []
    assert drain_instance_requests(None) == []


def test_inbox_permissions_private(tmp_path):
    if sys.platform.startswith("win"):
        return
    config = tmp_path / "cfg"
    assert post_instance_request(config, None) is True
    assert (config / "instance-inbox").stat().st_mode & 0o777 == 0o700
    assert _inbox_files(config)[0].stat().st_mode & 0o777 == 0o600


# ------------------------------------------------------------------
# main 接线
# ------------------------------------------------------------------


def test_main_wiring_forwards_and_polls():
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    # 第二实例投递在锁判定后、Qt 导入前
    qt_at = main_text.index("from PySide6.QtWidgets import QApplication")
    assert main_text.index("acquire_instance_lock(_instance_lock_path)") < qt_at
    assert "post_instance_request(_config_dir, _cli.open_files)" in main_text
    assert "已把文本文件交给" in main_text
    # 只有真持锁才轮询；bootstrap 默认不轮询
    assert "_lock.held" in main_text
    assert "instance_config_dir: Path | None = None" in main_text
    assert "drain_instance_requests(instance_config_dir)" in main_text
    assert "requestActivate()" in main_text


def _platform_config(home: Path) -> tuple[Path, dict[str, str]]:
    """与 test_ci_platform_closure 同口径的平台配置目录。"""
    if sys.platform == "darwin":
        config = home / "Library" / "Application Support" / "TypeType"
        return config, {"HOME": str(home)}
    if sys.platform.startswith("win"):
        config = home / "AppData" / "Roaming" / "TypeType"
        return config, {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
        }
    config = home / "c" / "typetype"
    return config, {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / "c"),
        "XDG_DATA_HOME": str(home / "d"),
    }


def _run_second_instance(tmp_path: Path, *args: str):
    home = tmp_path / "home"
    home.mkdir()
    config, overrides = _platform_config(home)
    held = acquire_instance_lock(config / "instance.lock", env={})
    assert held is not None and held.held
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", **overrides)
    try:
        proc = subprocess.run(
            [sys.executable, "main.py", *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
    finally:
        held.close()
    return proc, config


def test_second_instance_with_file_forwards_and_exits_0(tmp_path):
    target = tmp_path / "双击 打开.txt"
    target.write_text("转发正文\n", encoding="utf-8")
    proc, config = _run_second_instance(tmp_path, str(target))
    assert proc.returncode == 0, proc.stderr
    assert "已把文本文件交给" in proc.stdout
    # 请求落信箱、零播种（配置目录只有锁+信箱）
    assert drain_instance_requests(config) == [(str(target.resolve()),)]
    files = {p.name for p in config.rglob("*") if p.is_file()}
    assert files == {"instance.lock"}


def test_second_instance_without_file_asks_foreground(tmp_path):
    proc, config = _run_second_instance(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "来到前台" in proc.stdout
    assert drain_instance_requests(config) == [None]
