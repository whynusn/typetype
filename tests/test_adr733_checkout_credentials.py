"""ADR-733：checkout 不持久化凭据守卫。

探针实证（改前）：三 workflow 共 13 处 ``actions/checkout``
均未设 ``persist-credentials``，默认 true——GITHUB_TOKEN 被
写进工作区 ``.git/config``（extraheader），后续每个步骤、
每个 pip 安装的第三方包、打包脚本都能读到。release job
的 token 有 ``contents: write``，且同 job 还持有签名私钥
secret；其余 job 虽只读，token 落盘仍扩大暴露面。口径：
13 处全部 ``persist-credentials: false``；唯一需要联网
git 的 release 发布步骤改走显式 token URL（fetch 与 push
同形），不依赖落盘凭据。
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
NAMES = ["ci.yml", "multi-platform-tests.yml", "build-release.yml"]


def _checkouts() -> list[tuple[str, str, dict]]:
    found = []
    for name in NAMES:
        doc = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
        for job_name, job in doc["jobs"].items():
            for step in job.get("steps", []):
                if "actions/checkout@" in step.get("uses", ""):
                    found.append((name, job_name, step.get("with") or {}))
    return found


def test_all_checkouts_disable_persist_credentials() -> None:
    checkouts = _checkouts()
    assert len(checkouts) == 13
    for name, job_name, with_ in checkouts:
        assert with_.get("persist-credentials") is False, (name, job_name)


def test_release_checkout_keeps_full_history() -> None:
    release = [c for c in _checkouts() if c[1] == "release"]
    assert len(release) == 1
    assert release[0][2].get("fetch-depth") == 0


def test_no_git_remote_op_relies_on_persisted_credentials() -> None:
    text = (WF / "build-release.yml").read_text(encoding="utf-8")
    assert "git fetch origin" not in text
    assert "git push origin" not in text
    # fetch 与 push 都走显式 token URL
    assert text.count("x-access-token:${GH_TOKEN}@github.com") == 2
    assert "FETCH_HEAD" in text


def test_other_workflows_have_no_git_remote_ops() -> None:
    for name in ["ci.yml", "multi-platform-tests.yml"]:
        text = (WF / name).read_text(encoding="utf-8")
        for verb in ("git fetch", "git push", "git clone"):
            assert verb not in text, (name, verb)
