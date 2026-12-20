"""ADR-652 收口：打包形态 worker 子进程走标志分发，不拉起 GUI。

Nuitka standalone 下 sys.executable 是应用二进制、worker .py 已编译
进二进制；旧拼法 [sys.executable, worker.py] / [sys.executable, "-c",
...] 会启动第二个 GUI 实例——正则提取恒超时、L3 脚本恒失败、
seccomp 探测恒假。命令构造收敛到 worker_command 单点（runner 内
自带一份同口径），main.py 在导入 Qt 前按 --typetype-worker= 分发。
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.backend.integration import ott_script_runner as runner
from src.backend.integration import worker_command as wc

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_dev_commands_use_script_paths(monkeypatch):
    monkeypatch.setattr(wc, "is_compiled", lambda: False)
    regex_cmd = wc.worker_command("regex")
    assert regex_cmd[0] == sys.executable
    assert regex_cmd[1].endswith("regex_worker.py")
    assert Path(regex_cmd[1]).is_file()

    runner_cmd = wc.worker_command("script-runner", "/tmp/s.py")
    assert runner_cmd[1].endswith("ott_script_runner.py")
    assert Path(runner_cmd[1]).is_file()
    assert runner_cmd[2] == "/tmp/s.py"


def test_compiled_commands_use_flag_dispatch(monkeypatch):
    monkeypatch.setattr(wc, "is_compiled", lambda: True)
    assert wc.worker_command("regex") == [sys.executable, "--typetype-worker=regex"]
    assert wc.worker_command("script-runner", "/tmp/s.py") == [
        sys.executable,
        "--typetype-worker=script-runner",
        "/tmp/s.py",
    ]


def test_seccomp_probe_command_both_forms(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    dev_cmd = runner._seccomp_probe_command()
    assert dev_cmd[1].endswith("ott_script_runner.py")
    assert dev_cmd[2] == "--seccomp-probe"

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert runner._seccomp_probe_command() == [
        sys.executable,
        "--typetype-worker=seccomp-probe",
    ]


def test_main_dispatch_regex_worker():
    payload = json.dumps({"pattern": r"(?P<num>\d+)", "text": "a123b"})
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "main.py"), "--typetype-worker=regex"],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {"ok": True, "groups": {"num": "123"}}


def test_main_dispatch_script_runner_missing_script():
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "main.py"),
            "--typetype-worker=script-runner",
            "/nonexistent/script.py",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 1


def test_main_dispatch_unknown_worker_rejected():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "main.py"), "--typetype-worker=bogus"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 2


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="seccomp 仅 Linux")
def test_main_dispatch_seccomp_probe_matches_direct():
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "main.py"), "--typetype-worker=seccomp-probe"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    direct = subprocess.run(
        runner._seccomp_probe_command(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == direct.returncode
    assert proc.stdout.strip() == direct.stdout.strip()


def test_no_bare_worker_spawns_left_in_src():
    """src 内不得再有 [sys.executable, <脚本路径>] / "-c" 形态的 worker
    启动——一律经 worker_command / _seccomp_probe_command 单点。"""
    allowed = {"worker_command.py", "ott_script_runner.py"}
    offenders = []
    for path in (REPO_ROOT / "src").rglob("*.py"):
        if path.name in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if "[sys.executable," in text:
            offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert offenders == []
