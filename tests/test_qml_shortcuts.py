"""QML shortcut Bridge API introspection tests."""

from pathlib import Path
import re


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRIDGE_PATH = PROJECT_ROOT / "src/backend/presentation/bridge.py"
QML_DIR = PROJECT_ROOT / "src/qml"
RINUI_DIR = PROJECT_ROOT / "RinUI"


def _parse_bridge_api():
    source = BRIDGE_PATH.read_text(encoding="utf-8")
    signals = set()
    slots = set()
    properties = set()
    lines = source.split("\n")
    for m in re.finditer(r"^\s+(\w+)\s*=\s*Signal\(", source, re.MULTILINE):
        signals.add(m.group(1))
    for i, line in enumerate(lines):
        if line.strip().startswith("@Slot"):
            for j in range(i + 1, min(i + 3, len(lines))):
                m = re.match(r"\s+def\s+(\w+)", lines[j])
                if m:
                    slots.add(m.group(1))
                    break
    for i, line in enumerate(lines):
        if line.strip().startswith("@Property"):
            for j in range(i + 1, min(i + 3, len(lines))):
                m = re.match(r"\s+def\s+(\w+)", lines[j])
                if m:
                    properties.add(m.group(1))
                    break
    return slots, properties, signals


BRIDGE_SLOTS, BRIDGE_PROPERTIES, BRIDGE_SIGNALS = _parse_bridge_api()


def _get_qml_refs(source):
    refs = set()
    for m in re.finditer(r"appBridge\.(\w+)", source):
        refs.add(m.group(1))
    return refs


def test_wenlai_previous_segment_shortcut_matches_typesunny_ctrl_o():
    """Ctrl+O 上一段由 WindowShortcut 接管（shortcut-override 优先于 item 按键分发）。

    Keys.onPressed 中的同名分支会被 Shortcut 遮蔽成死代码（且历史上已漂移：
    LowerPane 版缺 wenlaiLoading 守卫），因此两个文件都不允许再出现
    `event.key === Qt.Key_O` 分支；行为契约由 Shortcut 断言承载。
    """
    typing_page = QML_DIR / "pages/TypingPage.qml"
    shortcuts = QML_DIR / "typing/TypingShortcuts.qml"
    lower_pane = QML_DIR / "typing/LowerPane.qml"
    tp_source = typing_page.read_text(encoding="utf-8")
    sc_source = shortcuts.read_text(encoding="utf-8")
    lp_source = lower_pane.read_text(encoding="utf-8")
    # 快捷键已随 Phase 4-part3 迁入 TypingShortcuts 组件，页面只留信号接线；
    # Phase 4-part7 起上一段触发判定迁入 TypingSegmentNavigator 组件
    assert 'sequence: "Ctrl+O"' in sc_source
    assert "onPrevSegmentRequested" in tp_source
    assert "typingSegmentNavigator.requestPrev(" in tp_source
    assert "event.key === Qt.Key_O" not in tp_source
    assert "event.key === Qt.Key_O" not in sc_source
    assert "event.key === Qt.Key_O" not in lp_source


def test_enter_shortcut_toggles_typing_pause():
    typing_page = QML_DIR / "pages/TypingPage.qml"
    shortcuts = QML_DIR / "typing/TypingShortcuts.qml"
    lower_pane = QML_DIR / "typing/LowerPane.qml"
    sc_source = shortcuts.read_text(encoding="utf-8")
    lp_source = lower_pane.read_text(encoding="utf-8")
    # Enter 分发已迁入 TypingShortcuts.handleKeyPress，页面经 pauseToggled 接线
    assert "Qt.Key_Return" in sc_source
    assert "Qt.Key_Enter" in sc_source
    assert "onPauseToggled" in typing_page.read_text(encoding="utf-8")
    assert "Qt.Key_Return" in lp_source
    assert "Qt.Key_Enter" in lp_source
    assert "toggleTypingPause" in BRIDGE_SLOTS


def test_lower_pane_rejects_middle_cursor_edits():
    source = (QML_DIR / "typing/LowerPane.qml").read_text(encoding="utf-8")
    assert "textArea.cursorPosition < currentText.length" in source
    assert "textArea.text = root.lastText" in source


def test_typing_panes_disable_horizontal_scrollbars():
    upper_pane = PROJECT_ROOT / "src/qml/typing/UpperPane.qml"
    lower_pane = PROJECT_ROOT / "src/qml/typing/LowerPane.qml"

    for pane in (upper_pane, lower_pane):
        source = pane.read_text(encoding="utf-8")

        assert "QQC.ScrollBar.horizontal: QQC.ScrollBar {" in source
        assert "policy: QQC.ScrollBar.AlwaysOff" in source
        assert "QQC.ScrollBar.vertical: QQC.ScrollBar {" in source
        assert "policy: QQC.ScrollBar.AsNeeded" in source


def test_linux_preedit_backspace_counts_as_backspace():
    lower_pane = PROJECT_ROOT / "src/qml/typing/LowerPane.qml"

    source = lower_pane.read_text(encoding="utf-8")

    assert "function isPreeditBackspace(preedit, growLength)" in source
    assert "root.lastPreeditText.indexOf(preedit) === 0" in source
    assert (
        "var preeditBackspace = isPreeditBackspace(preeditText, growLength)" in source
    )
    assert "if (preeditBackspace && !root.preeditBackspaceCountedOnPressed)" in source


def test_committed_text_backspace_does_not_count_as_backspace():
    lower_pane = PROJECT_ROOT / "src/qml/typing/LowerPane.qml"

    source = lower_pane.read_text(encoding="utf-8")

    assert (
        "event.key === Qt.Key_Backspace && appBridge "
        "&& !appBridge.isSpecialPlatform && preeditText.length > 0"
    ) in source
    assert "root.preeditBackspaceCountedOnPressed = true" in source
    assert "if (growLength < 0)" in source
    assert "appBridge.accumulateCorrection();" in source


def test_main_window_auto_pauses_when_deactivated():
    main_qml = QML_DIR / "Main.qml"
    source = main_qml.read_text(encoding="utf-8")
    assert "onActiveChanged" in source
    assert "pauseTypingFromWindowDeactivate" in BRIDGE_SLOTS


def test_settings_manual_wenlai_mode_shortcuts_live_on_slice_buttons():
    """S32（ADR-447）：手动换段说明弹窗已删，换段快捷键改由打字页分段
    导航按钮后缀表达（上一段[C^O] / 随机段[C^R] / 下一段[C^P]）；
    切到手动不再弹窗，开关本身即当前模式。

    旧契约（test_settings_manual_wenlai_mode_prompt_matches_typesunny）
    钉住弹窗文案；ADR-445 盘点时误以为快捷键已在按钮后缀上，实测
    按钮并无后缀——本轮先把后缀补上、再删弹窗，契约随之迁移。
    """
    settings_page = QML_DIR / "pages/SettingsPage.qml"
    wenlai_section = QML_DIR / "settings/WenlaiSection.qml"
    slice_status = QML_DIR / "typing/SliceStatusBar.qml"
    shortcuts = QML_DIR / "typing/TypingShortcuts.qml"
    source = settings_page.read_text(encoding="utf-8")
    source += "\n" + wenlai_section.read_text(encoding="utf-8")
    assert "wenlaiManualModeDialog" not in source
    assert "打完后不会自动发下一段" not in source
    status = slice_status.read_text(encoding="utf-8")
    assert 'qsTr("上一段[C^O]")' in status
    assert 'qsTr("随机段[C^R]")' in status
    assert 'qsTr("下一段[C^P]")' in status
    # 快捷键本身仍由 TypingShortcuts 接管（WindowShortcut 上下文）。
    sc_source = shortcuts.read_text(encoding="utf-8")
    assert 'sequence: "Ctrl+P"' in sc_source
    assert 'sequence: "Ctrl+O"' in sc_source
    assert 'sequence: "Ctrl+R"' in sc_source


def test_window_level_shortcuts_drive_wenlai_actions_without_text_focus():
    typing_page = QML_DIR / "pages/TypingPage.qml"
    shortcuts = QML_DIR / "typing/TypingShortcuts.qml"
    source = typing_page.read_text(encoding="utf-8")
    sc_source = shortcuts.read_text(encoding="utf-8")
    refs = _get_qml_refs(source)
    # Shortcut 对象已迁入 TypingShortcuts 组件，页面只留信号接线；
    # Phase 4-part7 起导航触发判定迁入 TypingSegmentNavigator 组件
    assert "Shortcut" in sc_source
    assert 'sequence: "Ctrl+R"' in sc_source
    assert 'sequence: "Meta+R"' in sc_source
    assert "onRandomRequested" in source
    assert "typingSegmentNavigator.requestRandom(" in source
    assert "loadRandomWenlaiText" in refs and "loadRandomWenlaiText" in BRIDGE_SLOTS
    assert 'sequence: "Ctrl+O"' in sc_source
    assert 'sequence: "Ctrl+P"' in sc_source
    assert "typingSegmentNavigator.requestPrev(" in source
    assert "typingSegmentNavigator.requestNext(" in source


def test_wenlai_button_is_disabled_and_spinner_only_while_loading():
    typing_page = QML_DIR / "pages/TypingPage.qml"
    tool_line = QML_DIR / "typing/ToolLine.qml"
    tp_refs = _get_qml_refs(typing_page.read_text(encoding="utf-8"))
    tl_source = tool_line.read_text(encoding="utf-8")
    assert "wenlaiLoading" in tp_refs and "wenlaiLoading" in BRIDGE_PROPERTIES
    assert "wenlaiLoading" in tl_source
    assert "enabled: !root.wenlaiLoading" in tl_source
    assert 'text: "晴发文[C^R]"' in tl_source
    assert "running: root.wenlaiLoading" in tl_source
    assert "visible: root.wenlaiLoading" in tl_source


def test_realtime_score_area_does_not_show_wenlai_segment_or_copy_score():
    score_area = QML_DIR / "typing/ScoreArea.qml"
    source = score_area.read_text(encoding="utf-8")
    assert "id: segmentNo" not in source
    assert (
        "wenlaiSegmentLabel" not in BRIDGE_PROPERTIES
        or "wenlaiSegmentLabel" not in source
    )
    assert "copyScoreMessage()" not in source


def test_history_area_shows_wenlai_segment_and_right_click_copies_record_score():
    history_area = QML_DIR / "typing/HistoryArea.qml"
    source = history_area.read_text(encoding="utf-8")
    assert '"段号"' in source
    assert 'TableModelColumn { display: "segmentNo" }' in source
    assert 'TableModelColumn { display: "speed" }' in source
    assert source.index('display: "segmentNo"') < source.index('display: "speed"')
    assert "Qt.RightButton" in source
    assert "copyToClipboard(rowData.scoreText)" in source
    assert "appNotificationManager.show" in source
    assert "已复制到剪贴板" in source


def test_history_area_uses_explicit_resizable_column_widths():
    history_area = QML_DIR / "typing/HistoryArea.qml"
    source = history_area.read_text(encoding="utf-8")
    assert "resizableColumns: true" in source
    assert "columnWidthProvider" not in source
    assert "setColumnWidth" in source
    assert "resetColumnWidths" in source


def test_titlebar_drag_area_is_enabled_with_native_mac_controls():
    title_bar = RINUI_DIR / "windows/TitleBar.qml"
    source = title_bar.read_text(encoding="utf-8")
    assert "enabled: root.window !== null" in source
    assert "startSystemMove()" in source


def test_ai_recommend_button_shows_ctrl_e_shortcut():
    tool_line = PROJECT_ROOT / "src/qml/typing/ToolLine.qml"
    tl = tool_line.read_text(encoding="utf-8")
    assert 'text: "AI 推荐[^E]"' in tl
    assert "enabled: !root.aiTextLoading" in tl
    assert "requestAiText()" in tl


def test_ctrl_e_shortcut_triggers_ai_text():
    """Ctrl+E 由 WindowShortcut 触发 AI 文本请求（Keys 分支已被遮蔽删除）。"""
    typing_page = PROJECT_ROOT / "src/qml/pages/TypingPage.qml"
    shortcuts = PROJECT_ROOT / "src/qml/typing/TypingShortcuts.qml"
    tp = typing_page.read_text(encoding="utf-8")
    sc = shortcuts.read_text(encoding="utf-8")
    # 词边界：Qt.Key_Enter 含子串 "Qt.Key_E"，裸 `in` 会误判
    assert not re.search(r"event\.key === Qt\.Key_E\b", tp)
    assert not re.search(r"event\.key === Qt\.Key_E\b", sc)
    assert "appBridge.requestAiText()" in tp
    assert 'sequence: "Ctrl+E"' in sc
    assert 'sequence: "Meta+E"' in sc


def test_tool_line_has_no_load_text_button():
    tool_line = PROJECT_ROOT / "src/qml/typing/ToolLine.qml"
    tl = tool_line.read_text(encoding="utf-8")
    assert "载文[F2]" not in tl
    assert "requestOpenSliceConfig" in tl  # signal still kept


def test_typing_end_copies_score_without_opening_end_dialog():
    typing_page = QML_DIR / "pages/TypingPage.qml"
    source = typing_page.read_text(encoding="utf-8")
    assert "copyScoreMessage" in BRIDGE_SLOTS
    assert "endDialog.open()" not in source
    assert "copyAggregateScore" in BRIDGE_SLOTS
    assert "copyAggregateScore()" not in source
