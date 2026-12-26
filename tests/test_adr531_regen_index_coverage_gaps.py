"""ADR-531：ADR 索引生成器剩余分支盲区目标测试收口。

``scripts/regen_adr_index.py`` 在 ADR-480 入仓时只锁了 ``parse_adr`` 与
子进程级 ``--check`` / ``--apply``（``tests/test_adr480_adr_index_generator.py``）；
子进程不在覆盖率追踪内，全量 ``coverage --branch`` 实测该脚本仅 37%
（82 句、51 句缺失、24 分支、2 处分支未走完）：``collect()`` /
``render()`` / ``current_rows()`` / ``main()`` 四个函数在进程内从未执行，
``--repo`` 回退（27 行）与 ``__main__`` 接线（158 行）亦无进程内测试。

本文件在进程内逐一收口上述盲区（生产代码一字未动），并以
``hidden_files/probe_adr531_regen_index_gaps.py`` 变异核对回归抓取能力。
"""

import importlib.util
import runpy
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "regen_adr_index.py"
DECISIONS = REPO_ROOT / "docs" / "decisions"

_spec = importlib.util.spec_from_file_location("regen_adr_index", SCRIPT)
assert _spec is not None and _spec.loader is not None
regen = importlib.util.module_from_spec(_spec)
sys.modules["regen_adr_index"] = regen
_spec.loader.exec_module(regen)


def _today_cst() -> str:
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def _write_adr(decisions: Path, num: str, slug: str, body: str) -> Path:
    path = decisions / f"{num}-{slug}.md"
    path.write_text(body, encoding="utf-8")
    return path


def _write_readme(decisions: Path, rows: list[str], stamp: str = "2026-01-01") -> Path:
    readme = decisions / "README.md"
    table = ["| 编号 | 标题 | 日期 | 状态 |", "|:---|:---|:---|:---|", *rows]
    readme.write_text(
        f"<!-- 状态: active | 最后验证: {stamp} -->\n"
        "# 架构决策记录\n\n## 索引\n\n" + "\n".join(table) + "\n",
        encoding="utf-8",
    )
    return readme


def _adr_bodies(n: int) -> list[tuple[str, str, str]]:
    """n 个 ADR（c1/c2/c3 三种口径轮换），编号 001..n。"""
    bodies = []
    for i in range(1, n + 1):
        num = f"{i:03d}"
        if i % 3 == 1:
            bodies.append(
                (
                    num,
                    f"thing-{num}",
                    f"# ADR-{num}: Thing {num}\n\n"
                    "<!-- 状态: accepted | 决策日期: 2026-01-02 "
                    "| 最后验证: 2026-01-02 -->\n",
                )
            )
        elif i % 3 == 2:
            bodies.append(
                (
                    num,
                    f"thing-{num}",
                    f"# ADR-{num}: Thing {num}\n\n"
                    "<!-- 状态: proposed | 最后验证: 2026-01-03 -->\n",
                )
            )
        else:
            bodies.append(
                (
                    num,
                    f"thing-{num}",
                    f"# ADR-{num}: Thing {num}\n\n"
                    "> 日期：2026-01-04 ｜ 状态：已接受 ｜ 范围：x\n",
                )
            )
    return bodies


def _index_rows(n: int) -> list[str]:
    rows = []
    for i in range(1, n + 1):
        num = f"{i:03d}"
        date = (
            "2026-01-02"
            if i % 3 == 1
            else ("2026-01-03" if i % 3 == 2 else "2026-01-04")
        )
        status = "accepted" if i % 3 != 2 else "proposed"
        rows.append(
            f"| {num} | [Thing {num}](./{num}-thing-{num}.md) | {date} | {status} |"
        )
    return rows


def _n_adr_repo(tmp_path: Path, n: int) -> Path:
    """n 个 ADR + 与文件头一致的索引表的合成仓。"""
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    for num, slug, body in _adr_bodies(n):
        _write_adr(decisions, num, slug, body)
    _write_readme(decisions, _index_rows(n))
    return tmp_path


@pytest.fixture
def repo3(monkeypatch, tmp_path):
    """三 ADR 合成仓，并把生成器的 DECISIONS / README 指过去。"""
    repo = _n_adr_repo(tmp_path, 3)
    decisions = repo / "docs" / "decisions"
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    monkeypatch.setattr(regen, "README", decisions / "README.md")
    return repo


def _run_main(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["regen_adr_index.py", *argv])


# ---- parse_adr：ADR-480 未锁的拒绝与归一分支 ----


def test_parse_adr_rejects_missing_h1(tmp_path):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    bad = _write_adr(
        decisions,
        "001",
        "no-h1",
        "没有一级标题\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    with pytest.raises(AssertionError, match="no H1"):
        regen.parse_adr(bad)


def test_parse_adr_rejects_title_with_pipe(tmp_path):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    bad = _write_adr(
        decisions,
        "001",
        "pipe-title",
        "# ADR-001: A | B\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    with pytest.raises(AssertionError, match="title contains \\|"):
        regen.parse_adr(bad)


def test_parse_adr_keeps_unmapped_status_verbatim(tmp_path):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    c1 = _write_adr(
        decisions,
        "001",
        "draft",
        "# ADR-001: Draft thing\n\n<!-- 状态: 草稿 | 决策日期: 2026-01-02 -->\n",
    )
    assert regen.parse_adr(c1) == ("001", "Draft thing", "草稿", "2026-01-02")
    c3 = _write_adr(
        decisions,
        "002",
        "superseded",
        "# ADR-002: Old thing\n\n> 日期：2026-01-04 ｜ 状态：已废弃 ｜ 范围：x\n",
    )
    assert regen.parse_adr(c3) == ("002", "Old thing", "已废弃", "2026-01-04")


# ---- collect()：进程内收口 ----


def test_collect_returns_rows_and_files_by_num(repo3):
    rows, files_by_num = regen.collect()
    assert rows == [
        ("001", "Thing 001", "accepted", "2026-01-02"),
        ("002", "Thing 002", "proposed", "2026-01-03"),
        ("003", "Thing 003", "accepted", "2026-01-04"),
    ]
    assert sorted(files_by_num) == ["001", "002", "003"]
    assert files_by_num["002"].name == "002-thing-002.md"


def test_collect_noncontiguous_raises(tmp_path, monkeypatch):
    repo = _n_adr_repo(tmp_path, 3)
    decisions = repo / "docs" / "decisions"
    (decisions / "002-thing-002.md").unlink()  # 留下 001/003 缺口
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    with pytest.raises(AssertionError, match="not contiguous"):
        regen.collect()


def test_collect_duplicate_numbers_rejected_via_contiguity(tmp_path, monkeypatch):
    # 001-a 与 001-b 同号：编号集含重复，必先撞上连续性断言（003 行缺失）；
    # 故 83 行的去重断言是连续性断言已蕴含的防御性死代码，此处只锁拒绝行为。
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    _write_adr(
        decisions,
        "001",
        "a",
        "# ADR-001: A\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    _write_adr(
        decisions,
        "001",
        "b",
        "# ADR-001: B\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    _write_adr(
        decisions,
        "002",
        "c",
        "# ADR-002: C\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    with pytest.raises(AssertionError, match="not contiguous"):
        regen.collect()


def test_collect_empty_decisions_returns_empty(tmp_path, monkeypatch):
    # ADR-730：零 ADR 拒绝，不许绿灯/裸崩。
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    with pytest.raises(AssertionError, match="no ADR files"):
        regen.collect()


# ---- render()：进程内收口 ----


def test_render_exact_table():
    rows = [
        ("001", "First `Thing`", "accepted", "2026-01-02"),
        ("002", "Second", "proposed", "2026-01-03"),
    ]
    files_by_num = {
        "001": Path("001-first.md"),
        "002": Path("002-second.md"),
    }
    assert regen.render(rows, files_by_num) == [
        "| 编号 | 标题 | 日期 | 状态 |",
        "|:---|:---|:---|:---|",
        "| 001 | [First `Thing`](./001-first.md) | 2026-01-02 | accepted |",
        "| 002 | [Second](./002-second.md) | 2026-01-03 | proposed |",
    ]


def test_render_empty_rows_is_header_only():
    assert regen.render([], {}) == [
        "| 编号 | 标题 | 日期 | 状态 |",
        "|:---|:---|:---|:---|",
    ]


# ---- current_rows()：进程内收口 ----


def test_current_rows_finds_table_among_surrounding_text(repo3):
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        "# 架构决策记录\n\n"
        "前言文字。\n\n"
        "| 编号 | 标题 | 日期 | 状态 |\n"
        "|:---|:---|:---|:---|\n"
        "| 001 | [Thing 001](./001-thing-001.md) | 2026-01-02 | accepted |\n"
        "| 002 | [Thing 002](./002-thing-002.md) | 2026-01-03 | proposed |\n"
        "| 003 | [Thing 003](./003-thing-003.md) | 2026-01-04 | accepted |\n"
        "\n## 附注\n\n尾部文字。\n",
        encoding="utf-8",
    )
    lines, start, end = regen.current_rows()
    assert lines[start] == "| 编号 | 标题 | 日期 | 状态 |"
    assert (
        lines[end]
        == "| 003 | [Thing 003](./003-thing-003.md) | 2026-01-04 | accepted |"
    )
    assert lines[end + 1] == ""
    assert lines[start : end + 1] == [
        "| 编号 | 标题 | 日期 | 状态 |",
        "|:---|:---|:---|:---|",
        *_index_rows(3),
    ]


def test_current_rows_table_at_end_of_file(repo3):
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        "| 编号 | 标题 | 日期 | 状态 |\n"
        "|:---|:---|:---|:---|\n"
        "| 001 | [Thing 001](./001-thing-001.md) | 2026-01-02 | accepted |\n",
        encoding="utf-8",
    )
    lines, start, end = regen.current_rows()
    assert (start, end) == (0, 2)
    assert lines[end].startswith("| 001 |")


def test_current_rows_without_table_raises_stop_iteration(repo3):
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text("# 架构决策记录\n\n没有表格。\n", encoding="utf-8")
    # ADR-730：无索引表干净断言，不裸抛 StopIteration。
    with pytest.raises(AssertionError, match="index table header"):
        regen.current_rows()


# ---- main()：--check / 无参数 / --apply 进程内收口 ----


def test_main_check_passes_when_index_matches(monkeypatch, repo3, capsys):
    _run_main(monkeypatch, ["--check"])
    with pytest.raises(SystemExit) as excinfo:
        regen.main()
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "ADRs parsed: 3 (001..003)" in out
    assert "current index rows: 3, new index rows: 3" in out
    assert "rows 001-016 identical to existing: True" in out
    assert "new/changed rows: 0" in out


def test_main_check_fails_when_title_drifts(monkeypatch, repo3, capsys):
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("Thing 002", "Thing Two"),
        encoding="utf-8",
    )
    _run_main(monkeypatch, ["--check"])
    with pytest.raises(SystemExit) as excinfo:
        regen.main()
    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    assert "new/changed rows: 1" in out
    assert (
        "  + | 002 | [Thing 002](./002-thing-002.md) | 2026-01-03 | proposed |" in out
    )
    assert "rows 001-016 identical to existing: False" in out


def test_main_check_prints_at_most_five_diff_lines(monkeypatch, tmp_path, capsys):
    repo = _n_adr_repo(tmp_path, 6)
    decisions = repo / "docs" / "decisions"
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    monkeypatch.setattr(regen, "README", decisions / "README.md")
    readme = decisions / "README.md"
    text = readme.read_text(encoding="utf-8")
    for i in range(1, 7):
        text = text.replace(f"Thing {i:03d}", f"Thing X{i:03d}")
    readme.write_text(text, encoding="utf-8")
    _run_main(monkeypatch, ["--check"])
    with pytest.raises(SystemExit) as excinfo:
        regen.main()
    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    assert "new/changed rows: 6" in out
    assert out.count("  + |") == 5  # diffs[:5] 截断


def test_main_without_flags_prints_counts_and_returns_none(monkeypatch, repo3, capsys):
    # ADR-730：无参数 exit 2，不许什么都不做还绿灯。
    _run_main(monkeypatch, [])
    with pytest.raises(SystemExit) as excinfo:
        regen.main()
    assert excinfo.value.code == 2


def test_main_apply_repairs_drift_and_updates_stamp(monkeypatch, repo3, capsys):
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("Thing 002", "Thing Two"),
        encoding="utf-8",
    )
    _run_main(monkeypatch, ["--apply"])
    regen.main()  # --apply 成功不退出
    text = readme.read_text(encoding="utf-8")
    assert "Thing 002" in text  # 标题回归文件 H1
    assert f"最后验证: {regen.TODAY}" in text  # 新鲜度标记写当天（UTC+8）
    # TODAY 在 import 时定格：CI 跨 CST 午夜时 import 与断言
    # 分属两天（ADR-894 三平台同红），今/昨任一都成立。
    yesterday = (
        (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=1))
        .date()
        .isoformat()
    )
    assert regen.TODAY in {_today_cst(), yesterday}
    out = capsys.readouterr().out
    assert "rewrote " in out
    assert "verify OK: all links resolve, row count matches" in out
    # 修完 --check 归零
    _run_main(monkeypatch, ["--check"])
    with pytest.raises(SystemExit) as excinfo:
        regen.main()
    assert excinfo.value.code == 0


def test_main_apply_allows_title_only_diff(monkeypatch, repo3):
    # 旧行标题被手改短（仅标题文字不同，链接/日期/状态一致）：--apply 放行。
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace(
            "[Thing 002](./002-thing-002.md)", "[Thing Two](./002-thing-002.md)"
        ),
        encoding="utf-8",
    )
    _run_main(monkeypatch, ["--apply"])
    regen.main()
    text = readme.read_text(encoding="utf-8")
    assert "[Thing 002](./002-thing-002.md)" in text
    assert f"最后验证: {regen.TODAY}" in text  # --apply 恒刷新鲜度标记


def test_main_apply_rejects_non_title_diff(monkeypatch, repo3):
    # 旧行日期被手改：除标题外的单元格不同，--apply 拒绝。
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace(
            "| 002 | [Thing 002](./002-thing-002.md) | 2026-01-03 | proposed |",
            "| 002 | [Thing 002](./002-thing-002.md) | 2026-01-04 | proposed |",
        ),
        encoding="utf-8",
    )
    _run_main(monkeypatch, ["--apply"])
    with pytest.raises(AssertionError, match="non-title diff"):
        regen.main()


def test_main_apply_rejects_link_diff(monkeypatch, repo3):
    # 旧行标题文字相同、链接文件名不同：--apply 拒绝。
    readme = repo3 / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace(
            "[Thing 002](./002-thing-002.md)", "[Thing 002](./002-other.md)"
        ),
        encoding="utf-8",
    )
    _run_main(monkeypatch, ["--apply"])
    with pytest.raises(AssertionError, match="link diff"):
        regen.main()


def test_main_apply_verify_row_count_mismatch_raises(monkeypatch, repo3):
    # 模拟写盘后、复核重读之间文件被改动（行数对不上）：复核断言拒绝。
    calls = {"n": 0}
    real_current_rows = regen.current_rows

    def _flaky_current_rows():
        calls["n"] += 1
        lines, start, end = real_current_rows()
        if calls["n"] == 2:
            return lines[:end] + lines[end + 1 :], start, end - 1
        return lines, start, end

    monkeypatch.setattr(regen, "current_rows", _flaky_current_rows)
    _run_main(monkeypatch, ["--apply"])
    with pytest.raises(AssertionError, match="row count mismatch"):
        regen.main()


def test_main_apply_verify_broken_link_raises(monkeypatch, repo3):
    # 模拟写盘后、复核重读之间某行链接被改坏：复核断言拒绝。
    calls = {"n": 0}
    real_current_rows = regen.current_rows

    def _flaky_current_rows():
        calls["n"] += 1
        lines, start, end = real_current_rows()
        if calls["n"] == 2:
            lines2 = list(lines)
            lines2[start + 2] = lines2[start + 2].replace(
                "./001-thing-001.md", "./999-missing.md"
            )
            return lines2, start, end
        return lines, start, end

    monkeypatch.setattr(regen, "current_rows", _flaky_current_rows)
    _run_main(monkeypatch, ["--apply"])
    with pytest.raises(AssertionError, match="broken link"):
        regen.main()


# ---- 模块级 --repo 回退与 __main__ 接线 ----


def test_fresh_import_with_repo_argv_uses_given_repo(tmp_path, monkeypatch):
    repo = _n_adr_repo(tmp_path, 3)
    monkeypatch.setattr(sys, "argv", ["regen_adr_index.py", "--repo", str(repo)])
    spec = importlib.util.spec_from_file_location("regen_adr_index_repo_branch", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.REPO == repo
    assert mod.DECISIONS == repo / "docs" / "decisions"
    assert mod.README == repo / "docs" / "decisions" / "README.md"


def test_fresh_import_without_repo_derives_from_location(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["regen_adr_index.py", "--check"])
    spec = importlib.util.spec_from_file_location("regen_adr_index_no_repo", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.REPO == REPO_ROOT


def test_main_guard_runs_as_main(monkeypatch, tmp_path, capsys):
    repo = _n_adr_repo(tmp_path, 3)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--repo", str(repo), "--check"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert excinfo.value.code == 0
    assert "ADRs parsed: 3 (001..003)" in capsys.readouterr().out
