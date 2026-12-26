"""ADR-732：workflow actions SHA 钉版守卫。

探针实证（改前）：三 workflow 共 41 处 ``uses:`` 全部引用浮动
大版本 tag（``actions/checkout@v4`` 等 6 个 action）。浮动 tag
可被上游移动：CI 实际跑的代码随 tag 漂移、与本地基线脱钩，
tag 被攻陷时更会直接执行恶意提交——而 release job 持有
``contents: write``。口径：全部改钉 40 位 commit SHA（取改前
浮动 tag 当时指向的提交，行为零变化），行尾注释标明对应
semver；同一 action 全仓只许一个 SHA；更新走 Dependabot
每周 PR（``.github/dependabot.yml``），不走浮动 tag。
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"
NAMES = ["ci.yml", "multi-platform-tests.yml", "build-release.yml"]

# 探针经 GitHub API 解析浮动 tag 得到：tag 指向的 commit 与
# 同 commit 上的 semver tag（setup-uv 的 v4 是 annotated tag，
# 已解引用到 commit）。升级时 SHA 与注释一起改，Dependabot
# 开的 PR 即如此。
EXPECTED = {
    "actions/checkout": (
        "11d5960a326750d5838078e36cf38b85af677262",
        "v4.4.0",
    ),
    "actions/setup-python": (
        "a26af69be951a213d495a4c3e4e4022e16d87065",
        "v5.6.0",
    ),
    "astral-sh/setup-uv": (
        "38f3f104447c67c051c4a08e39b64a148898af3a",
        "v4.2.0",
    ),
    "actions/upload-artifact": (
        "ea165f8d65b6e75b540449e92b4886f43607fa02",
        "v4.6.2",
    ),
    "actions/download-artifact": (
        "d3f86a106a0bac45b974a628896c90dbdf5c8093",
        "v4.3.0",
    ),
    "softprops/action-gh-release": (
        "3bb12739c298aeb8a4eeaf626c5b8d85266b0e65",
        "v2.6.2",
    ),
}

USES_RE = re.compile(
    r"^\s*(?:-\s+)?uses:\s*"
    r"(?P<action>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"
    r"@(?P<ref>[^\s#]+)"
    r"(?:\s+#\s*(?P<comment>\S+))?\s*$"
)


def _uses_lines() -> list[tuple[str, int, re.Match[str]]]:
    found = []
    for name in NAMES:
        lines = (WF / name).read_text(encoding="utf-8").splitlines()
        for lineno, line in enumerate(lines, 1):
            if "uses:" not in line:
                continue
            match = USES_RE.match(line)
            assert match, f"{name}:{lineno} uses 行形状不合规: {line!r}"
            found.append((name, lineno, match))
    return found


def test_every_uses_is_sha_pinned_with_semver_comment() -> None:
    found = _uses_lines()
    assert len(found) == 41
    for name, lineno, match in found:
        ref = match.group("ref")
        assert re.fullmatch(r"[0-9a-f]{40}", ref), (
            f"{name}:{lineno} {match.group('action')} 未钉 SHA: @{ref}"
        )
        comment = match.group("comment") or ""
        assert re.fullmatch(r"v\d+\.\d+\.\d+", comment), (
            f"{name}:{lineno} {match.group('action')} 缺 semver 注释"
        )


def test_action_inventory_and_single_sha_each() -> None:
    seen: dict[str, set[tuple[str, str]]] = {}
    for _name, _lineno, match in _uses_lines():
        seen.setdefault(match.group("action"), set()).add(
            (match.group("ref"), match.group("comment"))
        )
    assert set(seen) == set(EXPECTED), (
        f"action 清单漂移: {sorted(seen)} vs {sorted(EXPECTED)}"
    )
    for action, pins in seen.items():
        assert pins == {EXPECTED[action]}, (
            f"{action} 全仓只许一个钉版，实得 {sorted(pins)}"
        )


def test_no_floating_tag_anywhere_in_workflows() -> None:
    for name in NAMES:
        text = (WF / name).read_text(encoding="utf-8")
        assert not re.search(r"uses:[^\n]*@v\d+\s*(?:\n|$)", text), name


def test_workflows_still_parse_and_keep_jobs() -> None:
    expected_jobs = {
        "ci.yml": 5,
        "multi-platform-tests.yml": 3,
        "build-release.yml": 5,
    }
    for name, count in expected_jobs.items():
        doc = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
        assert len(doc["jobs"]) == count, name


def test_dependabot_watches_github_actions_weekly() -> None:
    doc = yaml.safe_load(
        (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    )
    assert doc["version"] == 2
    updates = doc["updates"]
    assert len(updates) == 1
    entry = updates[0]
    assert entry["package-ecosystem"] == "github-actions"
    assert entry["directory"] == "/"
    assert entry["schedule"]["interval"] == "weekly"
    limit = entry["open-pull-requests-limit"]
    assert isinstance(limit, int) and 1 <= limit <= 10
