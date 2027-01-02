"""ADR-731：GitHub workflow 假成功收口守卫。

探针实证（改前）：assert-version 无人 needs（版本不一致照样打包
发布）、upload-artifact 缺文件只 warn、gh-release 缺文件不失败、
三 workflow 无 timeout（挂死跑满 6 小时）、ci/multi 无 permissions
（默认宽权限）、build-release 顶层 contents:write 覆盖全部 job、
ruff/pytest 已在 uv.lock 却未钉版重装漂移、nuitka/annotate/
cryptography 未钉版、打包产物只查两个小文件不查可执行本体、
Windows WebEngine 只列印不失败。口径：没验收到不许绿灯。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
NAMES = ["ci.yml", "multi-platform-tests.yml", "build-release.yml"]


def _load(name: str) -> dict:
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _runs(job: dict) -> str:
    return "\n".join(str(s.get("run", "")) for s in job["steps"])


@pytest.mark.parametrize("name", NAMES)
def test_every_job_has_timeout(name: str) -> None:
    for job_id, job in _load(name)["jobs"].items():
        timeout = job.get("timeout-minutes")
        assert isinstance(timeout, int) and 0 < timeout <= 180, (
            f"{name}:{job_id} 缺 timeout-minutes（挂死会跑满默认 6 小时）"
        )


@pytest.mark.parametrize("name", NAMES)
def test_top_level_permissions_read_only(name: str) -> None:
    assert _load(name).get("permissions") == {"contents": "read"}, name


def test_only_release_job_can_write() -> None:
    jobs = _load("build-release.yml")["jobs"]
    for job_id, job in jobs.items():
        perms = job.get("permissions")
        if job_id == "release":
            assert perms == {"contents": "write"}
        else:
            assert perms is None, f"{job_id} 不应有 job 级权限提升"


def test_assert_version_gates_build_and_release() -> None:
    jobs = _load("build-release.yml")["jobs"]
    for job_id in ("build-linux", "build-windows", "build-macos", "release"):
        assert "assert-version" in (jobs[job_id].get("needs") or []), (
            f"{job_id} 必须 needs assert-version，否则版本不一致照样发布"
        )
    assert set(jobs["release"]["needs"]) == {
        "assert-version",
        "build-linux",
        "build-windows",
        "build-macos",
    }


def test_assert_version_rejects_empty_extraction() -> None:
    runs = _runs(_load("build-release.yml")["jobs"]["assert-version"])
    assert 'test -n "${pyproject_version}"' in runs
    assert 'test -n "${app_version}"' in runs


def test_upload_artifact_missing_file_is_error() -> None:
    jobs = _load("build-release.yml")["jobs"]
    uploads = [
        s
        for job in jobs.values()
        for s in job["steps"]
        if "upload-artifact" in str(s.get("uses", ""))
    ]
    assert len(uploads) == 3
    for step in uploads:
        assert step["with"]["if-no-files-found"] == "error"


def test_release_missing_file_is_error() -> None:
    steps = _load("build-release.yml")["jobs"]["release"]["steps"]
    release = [s for s in steps if "action-gh-release" in str(s.get("uses", ""))]
    assert len(release) == 1
    assert release[0]["with"]["fail_on_unmatched_files"] is True


@pytest.mark.parametrize("name", NAMES)
def test_no_unpinned_installs(name: str) -> None:
    text = (WF / name).read_text(encoding="utf-8")
    # ruff/pytest 已由 uv.lock 钉版，禁止未钉版重装漂移
    assert "uv pip install ruff" not in text
    assert "uv pip install pytest\n" not in text
    assert "--upgrade nuitka" not in text
    for match in re.finditer(
        r"(?:pip install|--with)\s+([A-Za-z0-9_.-]+)(==[^\s]+)?", text
    ):
        pkg, pin = match.group(1), match.group(2)
        if pkg in {"--disable-pip-version-check"}:
            continue
        assert pin, f"{name}: {pkg} 未钉版安装"


def test_packaged_executable_is_verified() -> None:
    jobs = _load("build-release.yml")["jobs"]
    assert 'test -x "$DIST_DIR/main"' in _runs(jobs["build-linux"])
    assert 'Test-Path "$distDir\\main.exe"' in _runs(jobs["build-windows"])
    assert "test -x" not in _runs(jobs["build-macos"])  # mac 用 [ -x ]
    assert '[ -x "$DIST_DIR/Contents/MacOS/main" ]' in _runs(jobs["build-macos"])


def test_webengine_presence_fails_all_platforms() -> None:
    jobs = _load("build-release.yml")["jobs"]
    for job_id in ("build-linux", "build-macos"):
        runs = _runs(jobs[job_id])
        assert 'find "$DIST_DIR" -iname "*WebEngine*"' in runs, job_id
    win = _runs(jobs["build-windows"])
    assert "if ($webEngine) { throw" in win
    assert "Write-Host" not in win  # 不许只列印不失败


@pytest.mark.parametrize("name", ["ci.yml", "multi-platform-tests.yml"])
def test_superseded_runs_cancelled(name: str) -> None:
    concurrency = _load(name).get("concurrency") or {}
    assert concurrency.get("cancel-in-progress") is True, name


def test_release_runs_never_cancelled() -> None:
    concurrency = _load("build-release.yml").get("concurrency") or {}
    assert concurrency.get("cancel-in-progress") is False
