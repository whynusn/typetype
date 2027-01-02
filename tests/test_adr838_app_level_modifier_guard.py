"""ADR-838：应用层键盘处理器修饰键收口（激活只认无修饰）。

探针实证：Alt+F4 乱序而不是关窗、Ctrl+Shift+V 被当剪贴板载文、
列表 Ctrl/Shift+Space 照样切换/删除、拖动柄 Ctrl+Up 照样调高、
弹窗 Esc 带修饰照样关窗。ADR-835 只收口了 RinUI 基类，本轮
补应用层自写 Keys 处理器。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAIN = "event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier"
ALTMETA = "(event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0"


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_typing_shortcuts_plain_and_exact_ctrl():
    s = _read("src/qml/typing/TypingShortcuts.qml")
    assert "var plain = event.modifiers === Qt.NoModifier" in s
    assert "var shortcutPressed = event.modifiers === Qt.ControlModifier" in s
    # 缩放放行 Shift（+ 号布局），Enter/F2/F3/F4 只认无修饰
    assert "var zoomPressed = shortcutPressed" in s
    assert "if (plain && (event.key === Qt.Key_Return" in s
    for fkey in ("Qt.Key_F2", "Qt.Key_F3", "Qt.Key_F4"):
        assert f"if (plain && event.key === {fkey})" in s
    # 旧的宽松判定不再出现
    assert "(event.modifiers & Qt.ControlModifier) ||" not in s


def test_lower_pane_same_guard():
    s = _read("src/qml/typing/LowerPane.qml")
    assert "event.modifiers === Qt.NoModifier" in s
    assert "var shortcutPressed = event.modifiers === Qt.ControlModifier" in s
    assert "(event.modifiers & Qt.ControlModifier) ||" not in s


def test_list_activation_plain_only():
    cases = {
        "src/qml/components/SubscriptionsDialog.qml": 3,
        "src/qml/hub/HubRegistryDiscoveryDialog.qml": 3,
        "src/qml/settings/FontManagerDialog.qml": 4,  # 含 Delete
        "src/qml/typing/TextSourceListPanel.qml": 3,
        "src/qml/profile/ProfileRecentResults.qml": 3,
        "src/qml/typing/TextInfoCard.qml": 3,
        "src/qml/typing/HistoryArea.qml": 3,
    }
    for rel, count in cases.items():
        assert _read(rel).count(PLAIN) >= count, rel


def test_repo_entries_ctrl_enter_variant_kept():
    s = _read("src/qml/components/RepoEntriesPanel.qml")
    # Enter 放行恰为 Ctrl 单独（既有变体），Space/左右只认无修饰
    assert s.count("event.modifiers !== Qt.ControlModifier) return") == 2
    assert s.count(PLAIN) >= 3
    assert "(event.modifiers & Qt.ControlModifier) !== 0)" in s


def test_escape_plain_only_everywhere():
    total = 0
    for path in (ROOT / "src/qml").rglob("*.qml"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "Keys.onEscapePressed" in line:
                total += 1
    guarded = 0
    for path in (ROOT / "src/qml").rglob("*.qml"):
        text = path.read_text(encoding="utf-8")
        guarded += text.count(PLAIN)
    assert total == 16
    # 16 处 Esc + 各列表激活守卫，守卫总数远超 Esc 数
    assert guarded >= 16 + 20


def test_nav_keys_reject_alt_meta_only():
    # 搜索框 Down 进列表三处 + 历史表方向/翻页 + 预览滚动
    assert ALTMETA in _read("src/qml/components/RepoEntriesPanel.qml")
    assert ALTMETA in _read("src/qml/typing/TextSourceListPanel.qml")
    assert ALTMETA in _read("src/qml/hub/HubRegistryDiscoveryDialog.qml")
    assert _read("src/qml/typing/HistoryArea.qml").count(ALTMETA) >= 5
    assert ALTMETA in _read("src/qml/typing/TextInfoCard.qml")


def test_splitter_plain_or_shift_only():
    s = _read("src/qml/typing/TypingMainLayout.qml")
    guard = "(Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)"
    assert s.count(guard) == 2
    # Shift x5 加速保留
    assert "modifiers & Qt.ShiftModifier ? 5 : 1" in s


def test_copy_requires_exact_ctrl():
    for rel in (
        "src/qml/typing/HistoryArea.qml",
        "src/qml/profile/ProfileRecentResults.qml",
    ):
        s = _read(rel)
        assert "event.modifiers === Qt.ControlModifier && event.key === Qt.Key_C" in s
