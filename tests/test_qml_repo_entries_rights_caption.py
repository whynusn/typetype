"""开源文库条目行权利展示接口测试（D4-part2）。

无需 Qt 的静态接口交叉检查：RepoEntriesPanel 的条目行在预览下方展示
权利行（作者 · 许可），数据来自 normalize_summary 透传的 author /
license（ADR-421）；只读展示，不改订阅/载入流程，不引入写操作。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/components/RepoEntriesPanel.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_rights_caption_helper_reads_author_and_license():
    code = _code(_read(COMPONENT))
    assert re.search(r"function _rightsCaption\(entry\)", code)
    assert "entry.author" in code
    assert "entry.license" in code
    # 许可值映射为中文展示：public-domain → 公有领域，original → 作者原创。
    assert '"public-domain"' in code and "公有领域" in code
    assert '"original"' in code and "作者原创" in code
    # 作者与许可用中点连接；任一缺失仍可单独显示，两者皆无返回空串。
    assert '" · "' in code
    assert 'return ""' in code


def test_entry_row_shows_rights_caption_below_preview():
    code = _code(_read(COMPONENT))
    assert "root._rightsCaption(rowRoot.entry)" in code
    # 权利行是独立 Caption 行，空串时隐藏，不占位。
    assert re.search(
        r"text: root\._rightsCaption\(rowRoot\.entry\)",
        code,
    )
    # 权利行后仍是原有预览/字数结构：不改选中、载入与刷新逻辑。
    assert "root.entryPreview(rowRoot.entry)" in code
    assert "rowRoot.entry.content_mode" in code
