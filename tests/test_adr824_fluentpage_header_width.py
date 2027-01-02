"""ADR-824：FluentPage 头部容器宽出视口 51px 根因修复。

盘点实证（真实 app 离屏探针，五页 × 560/800/1024 ×
100/125/150/200%）：宽出的是 Flickable 内的
headerContainer Row——此前 width 取整页宽，但
Flickable 已被 Page leftPadding（默认 56，个人中心/
载文 20）偏移，右缘宽出窗口 padding-5px（51/15px，
与窗宽/倍率无关）。当前无页面用 contentHeader、Row
高 0 且 Flickable clip，无可见溢出；但放入内容后
右段会被裁且无横向滚动可达，是潜伏真错误。

决策：headerContainer 与内容列同 x 同宽，头部与正文
左右缘对齐。文字不删，常规几何不变。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_header_container_aligns_with_content_column():
    page = _read("RinUI/windows/FluentPage.qml")
    assert 'objectName: "fluentPageHeaderContainer"' in page
    assert "x: container.x" in page
    assert "width: container.width" in page
    # 旧口径（整页宽叠加 leftPadding 偏移）不得回归（注释除外）。
    code = "\n".join(
        line for line in page.splitlines() if not line.lstrip().startswith("//")
    )
    assert "width: fluentPage.width" not in code


def test_content_column_geometry_contract_unchanged():
    page = _read("RinUI/windows/FluentPage.qml")
    # 内容列宽公式与居中口径保持原样（100%×1024×700 不回归）。
    assert (
        "width: Math.min(fluentPage.width - fluentPage.horizontalPadding * 2, "
        "fluentPage.wrapperWidth)" in page
    )
    assert "horizontalPadding: 56" in page
    # 两页自设 padding 20 的口径不变（15px 档同源修复）。
    for rel in ("src/qml/pages/ProfilePage.qml", "src/qml/pages/TextLoadHubPage.qml"):
        assert "horizontalPadding: 20" in _read(rel)


def test_local_modification_recorded():
    mods = _read("RinUI/LOCAL_MODIFICATIONS.md")
    assert "## 35. FluentPage 头部容器与内容列同宽" in mods
