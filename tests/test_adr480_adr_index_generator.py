"""ADR-480：ADR 索引生成器入仓 + CI 门禁。

收口 ADR-479 的已知遗留——生成器此前只活在目标工作区
``hidden_files/regen_adr_index.py``，索引的机械门禁依赖本机脚本、
不在 CI 里跑。本轮把脚本移入仓内 ``scripts/regen_adr_index.py``，
``--check`` 接进 CI（``.github/workflows/ci.yml`` 的 ``docs-index``
job）与本地 docs 校验（``scripts/verify-framework.sh`` 阶段 6）。

静态契约测试（不启动 Qt）：合成临时仓跑生成器子进程——
- 三种状态/日期提取口径（c1 决策日期 / c2 最后验证 / c3 引用行）
  与 ``已接受 → accepted`` 归一、反引号标题逐字保留；
- ``--check`` 在索引与文件头一致时 exit 0、漂移时 exit 1，
  ``--apply`` 能修漂移、重写新鲜度标记（UTC+8 当天），修完
  ``--check`` 归零；
- 编号不连续、缺状态标记时生成器拒绝（非零退出）；
- 生成器从自身位置推导仓根（不在 cwd 里找仓），且真实仓的
  索引当前就是一致的；
- CI 与 verify-framework.sh 里确实挂着 ``--check`` 门禁（改名、
  删 job、删阶段都会让断言失败）。
"""

import importlib.util
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "regen_adr_index.py"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
VERIFY_SCRIPT = REPO_ROOT / "scripts" / "verify-framework.sh"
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


def _three_adr_repo(tmp_path: Path) -> Path:
    """三个 ADR（c1/c2/c3 三种口径各一）+ 与文件头一致的索引表。"""
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    _write_adr(
        decisions,
        "001",
        "first-thing",
        "# ADR-001: First thing\n\n"
        "<!-- 状态: accepted | 决策日期: 2026-01-02 | 最后验证: 2026-01-02 -->\n",
    )
    _write_adr(
        decisions,
        "002",
        "second-thing",
        "# ADR-002: Second `Thing`\n\n<!-- 状态: proposed | 最后验证: 2026-01-03 -->\n",
    )
    _write_adr(
        decisions,
        "003",
        "third-thing",
        "# ADR-003: Third thing\n\n> 日期：2026-01-04 ｜ 状态：已接受 ｜ 范围：x\n",
    )
    _write_readme(
        decisions,
        [
            "| 001 | [First thing](./001-first-thing.md) | 2026-01-02 | accepted |",
            "| 002 | [Second `Thing`](./002-second-thing.md) | 2026-01-03 | proposed |",
            "| 003 | [Third thing](./003-third-thing.md) | 2026-01-04 | accepted |",
        ],
    )
    return tmp_path


def _run_generator(
    repo: Path, *args: str, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), *args],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(cwd) if cwd is not None else None,
        encoding="utf-8",
        errors="replace",
    )


def test_parse_adr_accepts_all_three_status_formats(tmp_path):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    c1 = _write_adr(
        decisions,
        "001",
        "c1",
        "# ADR-001: C1 title\n\n<!-- 状态: accepted | 决策日期: 2026-01-02 -->\n",
    )
    c2 = _write_adr(
        decisions,
        "002",
        "c2",
        "# ADR-002: C2 `code` title\n\n<!-- 状态: proposed | 最后验证: 2026-01-03 -->\n",
    )
    c3 = _write_adr(
        decisions,
        "003",
        "c3",
        "# ADR-003: C3 title\n\n> 日期：2026-01-04 ｜ 状态：已接受 ｜ 范围：x\n",
    )
    # c1：决策日期口径；c2：最后验证口径；c3：引用行口径。
    assert regen.parse_adr(c1) == ("001", "C1 title", "accepted", "2026-01-02")
    # 反引号代码段逐字保留（ADR-479 口径）；proposed 不归一。
    assert regen.parse_adr(c2) == ("002", "C2 `code` title", "proposed", "2026-01-03")
    # 引用行里的中文“已接受”同样归一为 accepted。
    assert regen.parse_adr(c3) == ("003", "C3 title", "accepted", "2026-01-04")


def test_parse_adr_rejects_missing_status(tmp_path):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    bad = _write_adr(
        decisions, "001", "no-status", "# ADR-001: No status\n\n正文，无状态标记。\n"
    )
    with pytest.raises(AssertionError, match="no status/date"):
        regen.parse_adr(bad)


def test_check_passes_when_index_matches_files(tmp_path):
    repo = _three_adr_repo(tmp_path)
    result = _run_generator(repo, "--check")
    assert result.returncode == 0, result.stdout
    assert "ADRs parsed: 3 (001..003)" in result.stdout
    assert "new/changed rows: 0" in result.stdout


def test_check_fails_when_title_drifts(tmp_path):
    repo = _three_adr_repo(tmp_path)
    readme = repo / "docs" / "decisions" / "README.md"
    # 模拟手改：把 002 行的反引号去掉（ADR-479 第 1 类漂移）。
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("Second `Thing`", "Second Thing"),
        encoding="utf-8",
    )
    result = _run_generator(repo, "--check")
    assert result.returncode == 1
    assert "Second `Thing`" in result.stdout  # 生成侧的正确行被报出来


def test_apply_repairs_drift_and_updates_stamp(tmp_path):
    repo = _three_adr_repo(tmp_path)
    readme = repo / "docs" / "decisions" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("Second `Thing`", "Second Thing"),
        encoding="utf-8",
    )
    applied = _run_generator(repo, "--apply")
    assert applied.returncode == 0, applied.stdout
    text = readme.read_text(encoding="utf-8")
    assert "Second `Thing`" in text  # 标题回归文件 H1
    assert f"最后验证: {_today_cst()}" in text  # 新鲜度标记写当天（UTC+8）
    assert _run_generator(repo, "--check").returncode == 0


def test_noncontiguous_numbers_fail(tmp_path):
    repo = _three_adr_repo(tmp_path)
    decisions = repo / "docs" / "decisions"
    (decisions / "002-second-thing.md").unlink()  # 留下 001/003 缺口
    result = _run_generator(repo, "--check")
    assert result.returncode != 0
    assert "not contiguous" in result.stderr


def test_generator_derives_repo_from_own_location(tmp_path):
    # 不带 --repo、在别的 cwd 跑：仍应检查脚本所在的真实仓并通过。
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout
    # ADR-1000：编号跨四位数，按数值排序、取完整编号（不再截三位）。
    adr_files = sorted(
        DECISIONS.glob("[0-9]*.md"), key=lambda f: int(f.name.split("-", 1)[0])
    )
    assert (
        f"ADRs parsed: {len(adr_files)} "
        f"(001..{adr_files[-1].name.split('-', 1)[0]})" in result.stdout
    )


def test_real_repo_index_is_current():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stdout
    assert "new/changed rows: 0" in result.stdout


def test_ci_runs_index_check():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "python3 scripts/regen_adr_index.py --check" in text
    assert "docs-index" in text  # job 名改了也会被发现


def test_verify_framework_runs_index_check():
    text = VERIFY_SCRIPT.read_text(encoding="utf-8")
    assert "scripts/regen_adr_index.py" in text
    assert "--check" in text
