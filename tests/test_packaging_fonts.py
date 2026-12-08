"""发版字体引用一致性门禁（Phase 4-part47，见 ADR-118）。

代码、QML 与打包 workflow 必须一致引用子集字体，全量字体只
作为仓库内的子集源存在、不得被任何运行期引用或打包引用。
历史教训：2026-05 子集文件被当成“多余字体”删除后，后续修
复把全部引用改回全量字体，分发包字体体积从约 1.3 MiB 回弹
到约 32.2 MiB，而 AGENTS.md / README / skill 文档仍写着“用子集”。
本测试锁死“代码与文档一致用子集”这一条，防止重蹈覆辙。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "build-release.yml"
FONT_SETUP = REPO_ROOT / "src" / "backend" / "config" / "font_setup.py"
TYPING_FONT_CONFIG = REPO_ROOT / "src" / "qml" / "typing" / "TypingFontConfig.qml"

FULL_NAMES = (
    "HarmonyOS_Sans_SC_Regular.ttf",
    "LXGWWenKai-Regular.ttf",
)
SUBSET_NAMES = (
    "HarmonyOS_Sans_SC_Regular-subset.ttf",
    "LXGWWenKai-Regular-subset.ttf",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_python_and_qml_reference_subset_fonts():
    assert "HarmonyOS_Sans_SC_Regular-subset.ttf" in _read(FONT_SETUP)
    assert "LXGWWenKai-Regular-subset.ttf" in _read(TYPING_FONT_CONFIG)


def test_workflow_ships_subset_fonts_in_all_jobs():
    text = _read(WORKFLOW)
    for name in SUBSET_NAMES:
        # 每任务各一处，共三个任务。
        assert text.count(f"resources/fonts/{name}=resources/fonts/{name}") == 3


def test_no_runtime_or_workflow_reference_to_full_fonts():
    # 注意：子集文件名不包含全量文件名（中间多了 -subset），
    # 因此下面是精确的全量引用检查，不会被子集引用误触发。
    locations = [FONT_SETUP, TYPING_FONT_CONFIG, WORKFLOW]
    for path in locations:
        text = _read(path)
        for name in FULL_NAMES:
            assert name not in text, f"{path} 仍引用全量字体 {name}"


def test_no_full_font_reference_anywhere_under_src():
    hits = []
    for path in sorted((REPO_ROOT / "src").rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name in FULL_NAMES:
            if name in text:
                hits.append(f"{path.relative_to(REPO_ROOT)}: {name}")
    assert hits == []
