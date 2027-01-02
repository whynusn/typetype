"""ADR-734：runner 镜像钉版守卫。

探针实证（改前）：三 workflow 共 13 个 job 全部使用浮动
``*-latest`` runner 标签（ubuntu/windows/macos）。GitHub
会静默把 latest 指向新镜像（OS 大版本、预装工具链、架构
都可能变），CI 实际跑的环境随上游漂移、与本地基线脱钩：
同一提交今天绿明天红（或反之）无从归因，release 打包的
glibc/工具链基线也随之漂移。口径：13 个 job 全部钉到
具体镜像标签（ubuntu-24.04 / windows-2025 / macos-15，
即改前 latest 的指向），升级走显式改标签的提交。
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
NAMES = ["ci.yml", "multi-platform-tests.yml", "build-release.yml"]
PINNED = {"ubuntu-24.04", "windows-2025", "macos-15"}


def _jobs() -> list[tuple[str, str, object]]:
    found = []
    for name in NAMES:
        doc = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
        for job_name, job in doc["jobs"].items():
            found.append((name, job_name, job.get("runs-on")))
    return found


def test_all_jobs_pin_runner_image() -> None:
    jobs = _jobs()
    assert len(jobs) == 13
    for name, job_name, runs_on in jobs:
        assert runs_on in PINNED, (name, job_name, runs_on)


def test_no_floating_latest_runner() -> None:
    for name in NAMES:
        text = (WF / name).read_text(encoding="utf-8")
        assert "-latest" not in text, name


def test_platform_coverage_preserved() -> None:
    by_image = {}
    for _, _, runs_on in _jobs():
        by_image[runs_on] = by_image.get(runs_on, 0) + 1
    assert by_image == {
        "ubuntu-24.04": 9,
        "windows-2025": 2,
        "macos-15": 2,
    }
