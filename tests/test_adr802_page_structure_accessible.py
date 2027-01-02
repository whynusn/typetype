"""ADR-802：页面结构无障碍收口（标题层级 + 当前页 + 装饰图）。

探针实证（离屏 + QAccessible）：Subtitle/Title 字级标题全是
StaticText，读屏不能按标题跳转；导航当前页只有视觉高亮，
按钮无 selectable/selected，读屏不知道自己在哪一页；两处
logo Image 是无名 Client 节点。Switch/CheckBox/PillButton
的 checked 状态 Qt 已给，不在本轮。Accessible.expanded 在
本 Qt 版本 QML 不存在（探针报错），展开态继续靠按钮名。

决策：RinUI Text 的 Subtitle 字级默认 Heading（该字级只作
标题用；Title/Display 是统计数字与大字，不自动升）；FluentPage
页面大标题显式 Heading；NavigationItem/SubItem 的
selectable+selected 跟 highlighted 同口径；logo 装饰图 ignored。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_subtitle_text_is_heading_others_static():
    src = (ROOT / "RinUI/components/Text/Text.qml").read_text(encoding="utf-8")
    assert "typography === Typography.Subtitle" in src
    assert "? Accessible.Heading : Accessible.StaticText" in src
    # Title/Display 不许自动升标题（统计数字/薄弱字大字会报假标题）
    assert "Typography.Title\n" not in src.split("Accessible.role:")[1].split("\n\n")[0]
    # Subtitle 在 src 的用法仍全部是标题语义（盘点锁死，新增用法须复核）
    uses = []
    for qml in (ROOT / "src").rglob("*.qml"):
        if "typography: Typography.Subtitle" in qml.read_text(encoding="utf-8"):
            uses.append(qml.name)
    assert sorted(uses) == [
        "InstantSourcePanel.qml",
        "ProfileLocalStatsHeader.qml",
        "SettingSectionHeader.qml",
    ]


def test_fluent_page_title_is_heading():
    src = (ROOT / "RinUI/windows/FluentPage.qml").read_text(encoding="utf-8")
    assert src.count("Accessible.role: Accessible.Heading") == 1
    # 5 个页面都给了 title，Heading 名即页面名
    pages = [
        p
        for p in (ROOT / "src/qml/pages").glob("*.qml")
        if "FluentPage {" in p.read_text(encoding="utf-8")
    ]
    assert len(pages) == 5
    for page in pages:
        assert 'title: qsTr("' in page.read_text(encoding="utf-8"), page


def test_navigation_current_page_selected():
    item = (ROOT / "RinUI/components/Navigation/NavigationItem.qml").read_text(
        encoding="utf-8"
    )
    assert "Accessible.selectable: true" in item
    assert "Accessible.selected: navigationItems.highlighted" in item
    sub = (ROOT / "RinUI/components/Navigation/NavigationSubItem.qml").read_text(
        encoding="utf-8"
    )
    assert "Accessible.selectable: true" in sub
    assert "Accessible.selected: highlighted" in sub


def test_logo_images_decorative_ignored():
    for rel in (
        "src/qml/typing/ToolLine.qml",
        "src/qml/profile/ProfileLocalStatsHeader.qml",
    ):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "images/TypeTypeLogo.png" in src
        assert "Accessible.ignored: true" in src
    # src 里 Image 只有这两处 logo，不许新增无名图片节点
    images = [
        qml.name
        for qml in (ROOT / "src").rglob("*.qml")
        if "\n        Image {" in qml.read_text(encoding="utf-8")
    ]
    assert sorted(images) == ["ProfileLocalStatsHeader.qml", "ToolLine.qml"]
