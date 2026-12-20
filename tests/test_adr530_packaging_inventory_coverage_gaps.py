"""ADR-530：分发包数据清单清查剩余分支盲区目标测试收口。

覆盖口径（与 ADR-526/527/529 一致）：缺失行按 coverage 缺失清单逐条
收口，复核后以复核报告为准；生产代码一字不动，只加测试锁定。

缺失清单（``tests/test_packaging_inventory.py`` 7 则合跑后，
``coverage --branch`` 实测 ``scripts/packaging_inventory.py`` 72%：
105 句、26 句缺失、32 分支、3 处分支未走完）：
- 93-94：``expand_includes`` 目录包含项缺失分支（文件形已覆盖）；
- 114：``unshipped_resource_files`` 无 ``resources/`` 早返分支；
- 168-187：``format_report`` 全函数未调用（含 MISSING / DRIFT /
  一致 / UNSHIPPED 四路分支）；
- 191-205：``main()`` 全函数未调用（含 ``--json`` / 缺失返回 1 /
  漂移返回 1 三路分支）；
- 209：``__main__`` 接线行未执行；
- 3 处分支未走完：目录缺失（92->93）、无 resources（113->114），
  以及生成器 / 条件表达式的一侧未走完（63 行 ``total_bytes`` 的
  ``p.is_file()`` 假侧、95/116 行 ``rglob`` 生成器的 ``is_file()``
  假侧、155 行 ``first is None`` 的 ``else []`` 侧——逐一覆盖，
  以复核报告为准）。

``__main__`` 接线行以 ``runpy.run_path`` 就地跑通（真实仓根，exit 0），
不留“子进程已锁行为”的口径外余项。
"""

from __future__ import annotations

import importlib.util
import io
import json
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "packaging_inventory.py"

_spec = importlib.util.spec_from_file_location("packaging_inventory", SCRIPT)
assert _spec is not None and _spec.loader is not None
inventory = importlib.util.module_from_spec(_spec)
sys.modules["packaging_inventory"] = inventory
_spec.loader.exec_module(inventory)

_FIXTURE_WORKFLOW = """\
jobs:
  build-linux:
    steps:
      - run: |
          python -m nuitka main.py \\
            --include-data-dir=resources/texts=resources/texts \\
            --include-data-files=resources/fonts/a.ttf=resources/fonts/a.ttf \\
            --noinclude-qt-translations
  build-windows:
    steps:
      - run: |
          python -m nuitka main.py `
            --include-data-dir=resources/texts=resources/texts `
            --include-data-files=resources/fonts/a.ttf=resources/fonts/a.ttf `
            --noinclude-qt-translations `
            --noinclude-dlls=Qt6WebEngine*
  build-macos:
    steps:
      - run: |
          python -m nuitka main.py \
            --include-data-dir=resources/texts=resources/texts \
            --include-data-files=resources/fonts/a.ttf=resources/fonts/a.ttf \
            --noinclude-qt-translations
"""


def _make_root(tmp_path: Path, workflow: str = _FIXTURE_WORKFLOW) -> Path:
    """合成仓根：workflow + 其包含项指向的真实文件。"""
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "build-release.yml").write_text(
        workflow, encoding="utf-8"
    )
    (tmp_path / "resources" / "texts").mkdir(parents=True)
    (tmp_path / "resources" / "texts" / "t.txt").write_text("t", encoding="utf-8")
    (tmp_path / "resources" / "fonts").mkdir(parents=True)
    (tmp_path / "resources" / "fonts" / "a.ttf").write_text("a", encoding="utf-8")
    return tmp_path


def _report(
    jobs: dict,
    drift: dict | None = None,
    unshipped: list[str] | None = None,
    unshipped_bytes: int = 0,
) -> dict:
    return {
        "jobs": jobs,
        "drift": drift or {},
        "unshipped_resource_files": unshipped or [],
        "unshipped_resource_bytes": unshipped_bytes,
    }


def _job(
    file_count: int = 0,
    total_bytes: int = 0,
    missing: list[str] | None = None,
) -> dict:
    return {
        "includes": [],
        "noincludes": [],
        "file_count": file_count,
        "total_bytes": total_bytes,
        "missing": missing or [],
    }


# A：expand_includes —— 目录缺失分支（93-94）与生成器假侧（95 行）
def test_expand_includes_dir_missing_reports_missing(tmp_path):
    files, missing = inventory.expand_includes(
        tmp_path,
        [inventory.DataInclude("dir", "gone-dir", "gone-dir")],
    )
    assert files == []
    assert missing == ["gone-dir"]


def test_expand_includes_dir_with_subdir_skips_non_files(tmp_path):
    (tmp_path / "data" / "sub").mkdir(parents=True)
    (tmp_path / "data" / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "data" / "sub" / "b.txt").write_text("bb", encoding="utf-8")
    files, missing = inventory.expand_includes(
        tmp_path, [inventory.DataInclude("dir", "data", "data")]
    )
    assert missing == []
    # 子目录本身不是文件（95 行生成器 is_file() 假侧），只收两个文件。
    assert {p.name for p in files} == {"a.txt", "b.txt"}


def test_expand_includes_empty_dir_expands_to_nothing(tmp_path):
    (tmp_path / "data").mkdir()
    files, missing = inventory.expand_includes(
        tmp_path, [inventory.DataInclude("dir", "data", "data")]
    )
    assert files == []
    assert missing == []


# B：unshipped_resource_files —— 无 resources 早返（114）与生成器假侧（116 行）
def test_unshipped_no_resources_dir_returns_empty(tmp_path):
    dead = inventory.unshipped_resource_files(tmp_path, [])
    assert dead == []


def test_unshipped_resources_with_subdir_skips_non_files(tmp_path):
    resources = tmp_path / "resources"
    (resources / "texts").mkdir(parents=True)
    (resources / "texts" / "t.txt").write_text("t", encoding="utf-8")
    (resources / "fonts").mkdir(parents=True)
    (resources / "fonts" / "full.ttf").write_text("full", encoding="utf-8")
    includes = [inventory.DataInclude("dir", "resources/texts", "resources/texts")]
    dead = inventory.unshipped_resource_files(tmp_path, includes)
    # 子目录本身不是文件（116 行生成器 is_file() 假侧）；已覆盖的
    # texts/t.txt 不列入（119 行 any() 真侧），只剩未覆盖的 full.ttf。
    assert [p.relative_to(tmp_path).as_posix() for p in dead] == [
        "resources/fonts/full.ttf"
    ]


# C：JobInventory.total_bytes —— 缺失文件跳过（63 行生成器假侧）
def test_job_total_bytes_skips_missing_files(tmp_path):
    real = tmp_path / "a.txt"
    real.write_text("abc", encoding="utf-8")
    job = inventory.JobInventory(
        name="build-linux", files=[real, tmp_path / "gone.txt"]
    )
    assert job.total_bytes == 3


# D：build_inventory —— 零任务 workflow（155 行 first is None 的 else 侧）
def test_build_inventory_no_jobs_returns_empty_report(tmp_path):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "build-release.yml").write_text(
        "jobs:\n", encoding="utf-8"
    )
    report = inventory.build_inventory(tmp_path)
    assert report["jobs"] == {}
    assert report["drift"] == {}
    assert report["unshipped_resource_files"] == []
    assert report["unshipped_resource_bytes"] == 0


# E：format_report —— MISSING / DRIFT / 一致 / UNSHIPPED 四路（168-187）
def test_format_report_clean_says_consistent_and_zero_unshipped():
    # ADR-730：三任务齐全才说「三任务一致」。
    report = _report(
        {
            name: _job(2, 2 * 1_048_576)
            for name in ("build-linux", "build-windows", "build-macos")
        }
    )
    text = inventory.format_report(report)
    assert "build-linux: 2 个文件，2.0 MiB，缺失 0 项" in text
    assert "三任务数据包含项一致，无漂移。" in text
    assert "resources/ 未进包文件 0 个，0.00 MiB" in text
    assert "MISSING" not in text
    assert "DRIFT" not in text
    assert "UNSHIPPED" not in text


def test_format_report_missing_drift_and_unshipped_all_listed():
    report = _report(
        {
            "build-linux": _job(1, 1_048_576, ["gone.txt"]),
            "build-windows": _job(2, 2_097_152),
        },
        drift={"build-windows": [["dir", "resources/other", "resources/other"]]},
        unshipped=["resources/fonts/full.ttf"],
        unshipped_bytes=1_048_576,
    )
    text = inventory.format_report(report)
    assert "build-linux: 1 个文件，1.0 MiB，缺失 1 项" in text
    assert "  MISSING gone.txt" in text
    assert (
        "DRIFT {'build-windows': [['dir', 'resources/other', 'resources/other']]}"
        in text
    )
    assert "resources/ 未进包文件 1 个，1.00 MiB" in text
    assert "  UNSHIPPED resources/fonts/full.ttf" in text


def test_format_report_empty_jobs_prints_headers_only():
    text = inventory.format_report(_report({}))
    # ADR-730：零任务不许自称三任务一致。
    assert "三任务数据包含项一致" not in text
    assert "resources/ 未进包文件 0 个，0.00 MiB" in text
    assert text.endswith("\n")


# F：main() —— 文本 / JSON / 缺失返回 1 / 漂移返回 1（191-205）
def test_main_text_mode_clean_returns_zero(tmp_path, capsys):
    root = _make_root(tmp_path)
    assert inventory.main(["--root", str(root)]) == 0
    out = capsys.readouterr().out
    assert "build-linux: 2 个文件" in out
    assert "三任务数据包含项一致，无漂移。" in out


def test_main_json_mode_returns_zero_and_valid_json(tmp_path, capsys):
    root = _make_root(tmp_path)
    assert inventory.main(["--root", str(root), "--json"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert set(parsed["jobs"]) == {"build-linux", "build-windows", "build-macos"}
    assert parsed["problems"] == []
    assert parsed["drift"] == {}
    assert parsed["jobs"]["build-linux"]["file_count"] == 2


def test_main_missing_include_returns_one(tmp_path, capsys):
    root = _make_root(tmp_path)
    (root / "resources" / "fonts" / "a.ttf").unlink()
    assert inventory.main(["--root", str(root)]) == 1
    assert "MISSING resources/fonts/a.ttf" in capsys.readouterr().out


def test_main_drift_returns_one(tmp_path, capsys):
    drifted = _FIXTURE_WORKFLOW.replace(
        "--include-data-dir=resources/texts=resources/texts",
        "--include-data-dir=resources/other=resources/other",
        1,
    )
    root = _make_root(tmp_path, workflow=drifted)
    # 漂移侧的包含项本身存在：缺失为空，返回 1 只能来自 drift 判定，
    # 这样变异丢掉 drift 一侧时本测试才会失败（M6）。
    (root / "resources" / "other").mkdir()
    (root / "resources" / "other" / "o.txt").write_text("o", encoding="utf-8")
    assert inventory.main(["--root", str(root)]) == 1
    assert "DRIFT" in capsys.readouterr().out


def test_main_default_root_is_script_parent(capsys):
    """不传 --root 时默认取脚本所在仓根（真实仓干净，返回 0）。"""
    assert inventory.main([]) == 0
    out = capsys.readouterr().out
    assert "build-linux" in out
    assert "三任务数据包含项一致，无漂移。" in out


# G：__main__ —— 接线行（209）
def test_script_as_main_exits_zero(monkeypatch: pytest.MonkeyPatch):
    """脚本作 __main__ 执行：末尾 sys.exit(main()) 走通、exit 0（209 行）。

    runpy 造的是另一份模块副本；main() 不传 argv，故 sys.argv 须先
     patch 成干净值，免得 pytest 自身参数被 argparse 误解析。
    """
    monkeypatch.setattr(sys, "argv", ["packaging_inventory.py"])
    buf = io.StringIO()
    with redirect_stdout(buf):
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(SCRIPT), run_name="__main__")
    assert excinfo.value.code == 0
    assert "三任务数据包含项一致，无漂移。" in buf.getvalue()
