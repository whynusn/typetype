"""ADR-736：发布通道正确性守卫——预发布不进 OTA、单份说明。

探针实证（改前）：build-release 对任何 ``v*`` tag 一律
``prerelease: false`` 且无条件把 version.json 推 main。
客户端版本比较认 ``0.5.0-rc1 > 0.4.5``（update_checker
``_version_gt`` 实测），所以打一个预发布 tag 就会把
预发布版 OTA 清单推给全体稳定用户，且 GitHub Release
还标成正式版。changelog 的前一 tag 取全仓版本排序第 2
名，热修复旧版/预发布 tag 不是最高版本时区间选错；
无前一 tag 时 Full Changelog 链接退化为 ``...vX``；
``generate_release_notes: true`` 与自有 body 并存还会
拼出第二份自动说明。口径：带连字符的 tag 是预发布，
只建 Release 供手动下载，不推 OTA 清单；changelog 前一
tag 取最近可达 tag，说明只保留自有一份。
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "build-release.yml"


def _release_steps() -> list[dict]:
    doc = yaml.safe_load(WF.read_text(encoding="utf-8"))
    return doc["jobs"]["release"]["steps"]


def _step(name: str) -> dict:
    return next(s for s in _release_steps() if s.get("name") == name)


def test_prerelease_tag_marked_prerelease() -> None:
    with_ = _step("创建 Release")["with"]
    assert with_["prerelease"] == "${{ contains(github.ref_name, '-') }}"


def test_prerelease_does_not_publish_ota_manifest() -> None:
    step = _step("发布 version.json 到 main")
    assert step["if"] == "${{ !contains(github.ref_name, '-') }}"


def test_single_changelog_source() -> None:
    with_ = _step("创建 Release")["with"]
    assert with_["generate_release_notes"] is False
    assert with_["body"] == "${{ steps.changelog.outputs.body }}"


def test_changelog_prev_tag_is_nearest_reachable() -> None:
    run = _step("生成变更说明")["run"]
    assert "git describe --tags --abbrev=0 --match 'v*' HEAD^" in run
    assert "sort=-v:refname" not in run


def test_changelog_compare_link_only_with_prev_tag() -> None:
    run = _step("生成变更说明")["run"]
    assert 'if [ -n "$PREV_TAG" ]; then' in run
    # Full Changelog 必须在条件块内，不能无条件输出
    assert run.index('if [ -n "$PREV_TAG" ]') < run.index("Full Changelog")
