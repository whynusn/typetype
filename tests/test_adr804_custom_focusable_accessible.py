"""ADR-804：自定义可聚焦项无障碍收口（静默 Tab 站）。

探针实证（离屏 + QAccessible）：src 里 activeFocusOnTab 的
自定义项中，列表/历史表 ADR-797 已命名，剩下三处获焦静默——
TextInfoCard 是无名 Border（Enter 翻展开态、展开态只在
chevron 图标里）、预览 Flickable 无读屏接口、上栏高度拖动柄
MouseArea 无读屏接口（当前高度无从得知）。

决策：卡片 Button 角色 + 标题名 + 字数/展开态 description
+ checkable/checked（无内容不报 checkable）；预览区 Pane +
「文本预览」；拖动柄 Splitter +「上栏高度」+ 高度描述
（行数/像素单一事实源），键盘调高真变才 Polite 播报。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_src_tab_stop_file_names_its_focusable():
    """src 里每个 activeFocusOnTab 所在文件必须有 Accessible.name。

    文件级盘点锁死：新增自定义 Tab 站漏命名即红（列表类
    ADR-797、卡片/预览/拖动柄本轮）。RinUI SegmentedItem
    的 Tab 站由 ADR-792/799 覆盖，不在此盘点。
    """
    import re

    offenders = []
    for qml in sorted((ROOT / "src").rglob("*.qml")):
        text = qml.read_text(encoding="utf-8")
        # activeFocusOnTab: false 是显式退出 Tab 链（ScoreArea
        # 成绩片/UpperPane），不是 Tab 站，不在此盘点。
        if re.search(r"activeFocusOnTab:(?!\s*false\b)", text) and (
            "Accessible.name" not in text
        ):
            offenders.append(qml.relative_to(ROOT).as_posix())
    assert offenders == []


def test_text_info_card_button_name_and_expanded_state():
    src = (ROOT / "src/qml/typing/TextInfoCard.qml").read_text(encoding="utf-8")
    assert "Accessible.role: Accessible.Button" in src
    assert "Accessible.name: root.title" in src
    # 字数与展开态进 description，无内容只报字数
    assert 'qsTr("%1字，%2")' in src
    assert 'qsTr("已展开")' in src
    assert 'qsTr("已折叠")' in src
    # 无内容翻不动：不报 checkable，checked 也不残留
    assert "Accessible.checkable: root.content.length > 0" in src
    assert "Accessible.checked: root.content.length > 0 && root._expanded" in src


def test_preview_flickable_named_pane():
    src = (ROOT / "src/qml/typing/TextInfoCard.qml").read_text(encoding="utf-8")
    assert "Accessible.role: Accessible.Pane" in src
    assert 'Accessible.name: qsTr("文本预览")' in src
    # 只在真溢出时进 Tab 链的既有口径不变
    assert "activeFocusOnTab: contentHeight > height" in src


def test_resize_handle_splitter_with_height_description():
    src = (ROOT / "src/qml/typing/TypingMainLayout.qml").read_text(encoding="utf-8")
    assert "Accessible.role: Accessible.Splitter" in src
    assert 'Accessible.name: qsTr("上栏高度")' in src
    assert (
        "Accessible.description:\n                                root.upperPaneHeightDescription()"
        in src
    )
    # 描述单一事实源：行高已知报行数、未知报像素、毒化不报假数
    assert "function upperPaneHeightDescription()" in src
    assert 'qsTr("约 %1 行")' in src
    assert 'qsTr("%1 像素")' in src
    # 键盘调高共用一入口，真变才播报（钳制到界不刷屏）；
    # ADR-813 步进抽 _stepHeight 与点击步进共用，播报条件
    # 改为步进返回真变
    assert "function _adjustByKeyboard(direction, modifiers)" in src
    assert "_adjustByKeyboard(-1, event.modifiers)" in src
    assert "_adjustByKeyboard(1, event.modifiers)" in src
    assert "if (_stepHeight(direction, modifiers))" in src
    assert "Accessible.announce(message," in src
