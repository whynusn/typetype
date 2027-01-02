"""ADR-481：CI 触发分支扩展到 dev/overhaul。

收口 ADR-480 的已知遗留——CI 的 ``docs-index`` job（与 lint /
format-check 等既有 job 同款触发范围）只在 push 到 main/develop 与
PR 到 main/develop 时跑；``dev/overhaul`` 是唯一开发分支、全部工作
都落在这里，CI 在开发分支上实际从不跑，门禁只靠本地
``verify-framework.sh``。本轮把 ``ci.yml`` 与
``multi-platform-tests.yml`` 的 push / pull_request 触发分支都扩到
``[ main, develop, dev/overhaul ]``。

静态契约测试（不启动 Qt）：解析两个 workflow 的 YAML，用 GitHub
分支模式语义（``*`` 不跨 ``/``、``**`` 跨段、其余逐字）模拟
push / pull_request 事件的触发判定——
- push 到 dev/overhaul 触发，push 到 main/develop 仍触发，push 到
  ``feature/x`` 不触发；
- PR 到 dev/overhaul 触发，PR 到 ``feature/x`` 不触发；
- 两个 workflow 的 job 一个不少（ci.yml 仍有 docs-index 且跑
  ``--check``；multi-platform 仍有 test-linux / test-windows）；
- ``build-release.yml`` 不动：仍只由 ``v*`` tag 触发，无 branches
  触发（发布流不在本轮范围）；
- ``docs/ARCHITECTURE.md`` 的 CI 门禁行已同步新触发范围（改触发
  不改文档会让文档说谎）。
"""

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
CI_YML = WORKFLOWS / "ci.yml"
MULTI_YML = WORKFLOWS / "multi-platform-tests.yml"
RELEASE_YML = WORKFLOWS / "build-release.yml"
ARCHITECTURE = REPO_ROOT / "docs" / "ARCHITECTURE.md"

EXPECTED_BRANCHES = ["main", "develop", "dev/overhaul"]


def _load_workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _on(data: dict) -> dict:
    # YAML 1.1：`on:` 会被解析为布尔 True 键。
    trigger = data.get("on", data.get(True))
    assert isinstance(trigger, dict), "workflow 缺少 on: 触发块"
    return trigger


def _branches(trigger: dict, event: str) -> list[str]:
    branches = trigger[event]["branches"]
    assert isinstance(branches, list), f"{event} 触发分支须为列表"
    return branches


def _pattern_matches(pattern: str, branch: str) -> bool:
    """GitHub 分支模式的最小语义：`**` 跨段、` * ` 不跨 `/`、其余逐字。

    只覆盖本仓用到的模式形状（精确名 + 通配），不实现 GitHub 的
    全部 glob 方言；精确名走逐字相等。
    """
    if "*" not in pattern:
        return pattern == branch
    regex = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            regex += ".*"
            i += 2
        elif pattern[i] == "*":
            regex += "[^/]*"
            i += 1
        else:
            regex += re.escape(pattern[i])
            i += 1
    return re.fullmatch(regex, branch) is not None


def _triggers(trigger: dict, event: str, branch: str) -> bool:
    return any(_pattern_matches(p, branch) for p in _branches(trigger, event))


@pytest.mark.parametrize("workflow", [CI_YML, MULTI_YML])
def test_trigger_branches_include_dev_overhaul(workflow):
    trigger = _on(_load_workflow(workflow))
    for event in ("push", "pull_request"):
        branches = _branches(trigger, event)
        assert branches == EXPECTED_BRANCHES, (
            f"{workflow.name} {event} 触发分支应为 {EXPECTED_BRANCHES}，实为 {branches}"
        )


@pytest.mark.parametrize("workflow", [CI_YML, MULTI_YML])
def test_push_to_dev_overhaul_triggers(workflow):
    trigger = _on(_load_workflow(workflow))
    assert _triggers(trigger, "push", "dev/overhaul")
    assert _triggers(trigger, "push", "main")
    assert _triggers(trigger, "push", "develop")
    assert not _triggers(trigger, "push", "feature/x")
    assert not _triggers(trigger, "push", "dev/other")


@pytest.mark.parametrize("workflow", [CI_YML, MULTI_YML])
def test_pr_to_dev_overhaul_triggers(workflow):
    trigger = _on(_load_workflow(workflow))
    assert _triggers(trigger, "pull_request", "dev/overhaul")
    assert _triggers(trigger, "pull_request", "main")
    assert not _triggers(trigger, "pull_request", "feature/x")


def test_ci_jobs_intact_and_docs_index_runs_check():
    data = _load_workflow(CI_YML)
    jobs = data["jobs"]
    # ADR-492 在 ci.yml 新增 layering job（分层门禁进 CI）：job 集合
    # 的增减必须是有意的，改集合时同步改本断言，不得悄悄加 job。
    assert set(jobs) == {
        "config-python314",
        "lint",
        "format-check",
        "docs-index",
        "layering",
    }, f"ci.yml job 集合不应增减，实为 {sorted(jobs)}"
    steps = jobs["docs-index"]["steps"]
    assert any(
        "scripts/regen_adr_index.py --check" in str(step.get("run", ""))
        for step in steps
    ), "docs-index job 必须仍跑 regen_adr_index.py --check"
    layering_steps = jobs["layering"]["steps"]
    assert any(
        "python3 scripts/check_layering.py" in str(step.get("run", ""))
        for step in layering_steps
    ), "layering job 必须仍跑 python3 scripts/check_layering.py"


def test_multi_platform_jobs_intact():
    data = _load_workflow(MULTI_YML)
    jobs = data["jobs"]
    assert {"test-linux", "test-windows"} <= set(jobs), (
        f"multi-platform-tests.yml 须保留 test-linux/test-windows，实为 {sorted(jobs)}"
    )


def test_build_release_still_tag_only():
    data = _load_workflow(RELEASE_YML)
    trigger = _on(data)
    assert "branches" not in trigger.get("push", {}), (
        "build-release.yml 不应新增 branches 触发（发布流只走 v* tag）"
    )
    assert trigger["push"]["tags"] == ["v*"]


def test_architecture_documents_new_trigger_scope():
    text = ARCHITECTURE.read_text(encoding="utf-8")
    assert "dev/overhaul" in text
    assert "push 到 main/develop、PR 到 main/develop 时跑" not in text, (
        "ARCHITECTURE.md 的 CI 门禁行仍写旧触发范围，须同步为含 dev/overhaul"
    )
    assert "不触发 CI" not in text, (
        "ARCHITECTURE.md 仍写着开发分支不触发 CI 的旧注意，须按新范围改写"
    )
