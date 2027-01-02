"""ADR-834：搜索框 Esc 清空收口（RinUI TextField opt-in）。

三处搜索框的清除钮都是 NoFocus、不进 Tab 链，键盘清空只能
逐字退格；发现弹窗里 Esc 直接关窗、搜索词保留。基类加
escapeClearEnabled（默认关）：有词 Esc 清空并吞键，空框不
接管、Esc 冒泡到弹窗关窗兜底；表单字段默认不开。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD = (ROOT / "RinUI/components/Text/TextField.qml").read_text(encoding="utf-8")


def test_textfield_escape_clear_opt_in_default_off():
    assert "property bool escapeClearEnabled: false" in FIELD
    # 通用 onPressed：特定键处理器默认吞键、放行不了空框 Esc
    assert "Keys.onPressed: function(event)" in FIELD
    assert "Keys.onEscapePressed" not in FIELD
    assert "event.key === Qt.Key_Escape" in FIELD
    assert "root.escapeClearEnabled && root.text.length > 0" in FIELD
    assert 'root.text = ""' in FIELD
    assert "event.accepted = true" in FIELD


def test_three_search_fields_opt_in():
    for rel in (
        "src/qml/components/RepoEntriesPanel.qml",
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "src/qml/typing/TextSourceListPanel.qml",
    ):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert text.count("escapeClearEnabled: true") == 1, rel


def test_no_other_field_opts_in():
    # 表单/登录/ComboBox 内层框 Esc 语义不变：全仓只有三处开启
    hits = []
    for path in list((ROOT / "src/qml").rglob("*.qml")) + list(
        (ROOT / "RinUI").rglob("*.qml")
    ):
        if "escapeClearEnabled: true" in path.read_text(encoding="utf-8"):
            hits.append(path.relative_to(ROOT).as_posix())
    assert sorted(hits) == [
        "src/qml/components/RepoEntriesPanel.qml",
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "src/qml/typing/TextSourceListPanel.qml",
    ]
