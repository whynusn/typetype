"""分发包数据清单清查门禁（Phase 4-part47，见 ADR-118）。

只测纯标准库的 ``scripts/packaging_inventory.py``，不跑 Nuitka、
不联网。仓库根断言负责锁死两件事：

- 三个打包任务的数据包含项一致、全部存在、都排除 Qt 翻译；
- 发版字体是子集字体；``resources/`` 下未进包的文件只能是
  两份全量字体（子集源，有意保留，见 ADR-118），旧 logo 与截图
  之类的死文件一旦重现就会让断言失败。
"""

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "packaging_inventory.py"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "build-release.yml"

_spec = importlib.util.spec_from_file_location("packaging_inventory", SCRIPT)
assert _spec is not None and _spec.loader is not None
inventory = importlib.util.module_from_spec(_spec)
sys.modules["packaging_inventory"] = inventory
_spec.loader.exec_module(inventory)

FULL_FONTS = {
    "resources/fonts/HarmonyOS_Sans_SC_Regular.ttf",
    "resources/fonts/LXGWWenKai-Regular.ttf",
}
SUBSET_FONTS = {
    "resources/fonts/HarmonyOS_Sans_SC_Regular-subset.ttf",
    "resources/fonts/LXGWWenKai-Regular-subset.ttf",
}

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
"""


def test_parse_workflow_groups_jobs_and_includes():
    jobs = inventory.parse_workflow(_FIXTURE_WORKFLOW)
    assert set(jobs) == {"build-linux", "build-windows"}
    for job in jobs.values():
        assert [i.key() for i in job["includes"]] == [
            ("dir", "resources/texts", "resources/texts"),
            ("files", "resources/fonts/a.ttf", "resources/fonts/a.ttf"),
        ]
        assert "qt-translations" in job["noincludes"]


def test_parse_workflow_drift_is_visible(tmp_path):
    drifted = _FIXTURE_WORKFLOW.replace(
        "--include-data-dir=resources/texts=resources/texts",
        "--include-data-dir=resources/other=resources/other",
        1,
    )
    jobs = inventory.parse_workflow(drifted)
    sets = {name: {i.key() for i in job["includes"]} for name, job in jobs.items()}
    assert sets["build-linux"] != sets["build-windows"]


def test_expand_includes_reports_missing_and_expands_dirs(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "data" / "b.txt").write_text("bb", encoding="utf-8")
    includes = [
        inventory.DataInclude("dir", "data", "data"),
        inventory.DataInclude("files", "gone.txt", "gone.txt"),
    ]
    files, missing = inventory.expand_includes(tmp_path, includes)
    assert {p.name for p in files} == {"a.txt", "b.txt"}
    assert missing == ["gone.txt"]


def test_unshipped_detection_covers_only_listed_paths(tmp_path):
    resources = tmp_path / "resources"
    (resources / "fonts").mkdir(parents=True)
    (resources / "fonts" / "a-subset.ttf").write_text("s", encoding="utf-8")
    (resources / "fonts" / "a.ttf").write_text("full", encoding="utf-8")
    (resources / "images").mkdir()
    (resources / "images" / "logo.png").write_text("p", encoding="utf-8")
    includes = [
        inventory.DataInclude(
            "files", "resources/fonts/a-subset.ttf", "resources/fonts/a-subset.ttf"
        ),
        inventory.DataInclude(
            "files", "resources/images/logo.png", "resources/images/logo.png"
        ),
    ]
    dead = inventory.unshipped_resource_files(tmp_path, includes)
    assert [p.relative_to(tmp_path).as_posix() for p in dead] == [
        "resources/fonts/a.ttf"
    ]


def test_repo_workflow_includes_exist_and_match_across_jobs():
    report = inventory.build_inventory(REPO_ROOT)
    assert set(report["jobs"]) == {"build-linux", "build-windows", "build-macos"}
    for job in report["jobs"].values():
        assert job["missing"] == []
        assert "qt-translations" in job["noincludes"]
    assert report["drift"] == {}


def test_repo_ships_subset_fonts_not_full_fonts():
    report = inventory.build_inventory(REPO_ROOT)
    for job in report["jobs"].values():
        shipped = {src for _, src, _ in job["includes"]}
        assert SUBSET_FONTS <= shipped
        assert not (FULL_FONTS & shipped)
    # 未进包的只能是两份全量字体（子集源）；死文件重现即失败。
    assert set(report["unshipped_resource_files"]) == FULL_FONTS


def test_subset_fonts_are_real_ttf_and_smaller_than_full():
    for subset_name, full_name in zip(sorted(SUBSET_FONTS), sorted(FULL_FONTS)):
        subset = REPO_ROOT / subset_name
        full = REPO_ROOT / full_name
        # 注意：历史子集文件实为 WOFF2 容器（魔数 wOF2），虽然后缀是
        # .ttf；Qt 实测可加载（族名与全量一致，见 ADR-118），故两种
        # 魔数都接受，不要误把 WOFF2 当成损坏文件。
        assert subset.read_bytes()[:4] in (b"\x00\x01\x00\x00", b"wOF2")
        assert 0 < subset.stat().st_size < full.stat().st_size
    total_subset = sum((REPO_ROOT / name).stat().st_size for name in SUBSET_FONTS)
    total_full = sum((REPO_ROOT / name).stat().st_size for name in FULL_FONTS)
    # 实测：子集约 1.3 MiB，全量约 32.2 MiB；门禁放宽到 5 MiB / 20 MiB
    # 防回归时数值漂移，不锁死精确字节。
    assert total_subset < 5 * 1024 * 1024
    assert total_full > 20 * 1024 * 1024
