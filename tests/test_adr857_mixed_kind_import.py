"""混合类型拖放/粘贴分组导入（ADR-857）。

拖放/粘贴分类此前「第一个可认文件决定类型」，文本+字体
一起拖只进一半、其余静默丢弃，跟打页 Ctrl+V 多个文本
只载入第一个。本轮按类型分组全收、逐组分发（字体→
快照→文本，自动先行、交互殿后）。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class FakeClipboard:
    def __init__(self, text="", urls=None):
        self._text = text
        self._urls = urls

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def _groups(urls):
    usecase = LoadTextUseCase(
        text_gateway=None, clipboard_reader=FakeClipboard(urls=urls)
    )
    return usecase.clipboard_import_groups()


def test_groups_collect_all_kinds_in_first_seen_order():
    groups = _groups(
        [
            "file:///tmp/a.txt",
            "file:///tmp/f.ttf",
            "file:///tmp/b.md",
            "file:///tmp/snap.json",
            "file:///tmp/g.otf",
            "file:///tmp/x.png",
            "https://example.com/c.txt",
        ]
    )
    assert groups == [
        ("text", ["file:///tmp/a.txt", "file:///tmp/b.md"]),
        ("font", ["file:///tmp/f.ttf", "file:///tmp/g.otf"]),
        ("snapshot", ["file:///tmp/snap.json"]),
    ]


def test_groups_snapshot_first_only_and_text_capped():
    # ADR-860：快照同批全收批量预览（至多 20），不再只取第一个
    groups = _groups(
        ["file:///tmp/one.json", "file:///tmp/two.json"]
        + [f"file:///tmp/{i}.txt" for i in range(25)]
    )
    assert groups[0] == (
        "snapshot",
        ["file:///tmp/one.json", "file:///tmp/two.json"],
    )
    assert groups[1][0] == "text"
    assert len(groups[1][1]) == 20


def test_groups_empty_and_first_group_compat():
    assert _groups(["file:///tmp/x.png"]) == []
    assert _groups(None) == []
    usecase = LoadTextUseCase(
        text_gateway=None,
        clipboard_reader=FakeClipboard(urls=["file:///tmp/f.ttf", "file:///tmp/a.txt"]),
    )
    # 旧口径保留首组
    assert usecase.clipboard_import_files() == ("font", ["file:///tmp/f.ttf"])


def _bridge(groups_result=None, files_result=None):
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    bridge.clipboardImportRequested = SimpleNamespace(
        emitted=[],
        emit=lambda k, u: bridge.clipboardImportRequested.emitted.append((k, u)),
    )
    adapter = SimpleNamespace(loadTextFromClipboard=MagicMock())
    if groups_result is not None:
        adapter.clipboard_import_groups = lambda: groups_result
    if files_result is not None:
        adapter.clipboard_import_files = lambda: files_result
    bridge._text_adapter = adapter
    bridge._load_clipboard_like_text = MagicMock()
    bridge._clipboard_repo_url = lambda: ""
    return bridge


def test_bridge_slot_returns_groups_with_first_group_compat():
    bridge = _bridge(
        groups_result=[
            ("text", ["file:///tmp/a.txt"]),
            ("font", ["file:///tmp/f.ttf", "file:///tmp/g.ttc"]),
        ]
    )
    assert bridge.clipboardImportFiles() == {
        "kind": "text",
        "urls": ["file:///tmp/a.txt"],
        "groups": [
            {"kind": "text", "urls": ["file:///tmp/a.txt"]},
            {"kind": "font", "urls": ["file:///tmp/f.ttf", "file:///tmp/g.ttc"]},
        ],
    }


def test_bridge_groups_poisoned_filtered_and_merged():
    bridge = _bridge(
        groups_result=[
            ("bogus", ["file:///tmp/x.txt"]),
            ("text", [123, "", "file:///tmp/a.txt"]),
            ("text", ["file:///tmp/b.md"]),
            ("snapshot", ["file:///tmp/one.json", "file:///tmp/two.json"]),
            "junk",
            ("font", "file:///tmp/f.ttf"),
        ]
    )
    assert bridge.clipboardImportFiles()["groups"] == [
        {"kind": "text", "urls": ["file:///tmp/a.txt", "file:///tmp/b.md"]},
        {
            "kind": "snapshot",
            "urls": ["file:///tmp/one.json", "file:///tmp/two.json"],
        },  # ADR-860
    ]


def test_bridge_groups_falls_back_to_old_adapter():
    bridge = _bridge(files_result=("font", ["file:///tmp/f.ttf"]))
    assert bridge.clipboardImportFiles()["groups"] == [
        {"kind": "font", "urls": ["file:///tmp/f.ttf"]}
    ]


def test_bridge_load_clipboard_mixed_and_multi_text_divert():
    mixed = [("text", ["file:///tmp/a.txt"]), ("font", ["file:///tmp/f.ttf"])]
    bridge = _bridge(groups_result=mixed)
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == [
        (
            "mixed",
            [
                {"kind": "text", "urls": ["file:///tmp/a.txt"]},
                {"kind": "font", "urls": ["file:///tmp/f.ttf"]},
            ],
        )
    ]
    bridge._load_clipboard_like_text.assert_not_called()

    multi_text = [("text", ["file:///tmp/a.txt", "file:///tmp/b.md"])]
    bridge = _bridge(groups_result=multi_text)
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted[0][0] == "mixed"


def test_bridge_load_clipboard_single_text_and_font_unchanged():
    bridge = _bridge(groups_result=[("text", ["file:///tmp/a.txt"])])
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == []
    bridge._load_clipboard_like_text.assert_called_once()

    bridge = _bridge(groups_result=[("font", ["file:///tmp/f.ttf"])])
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == [("font", ["file:///tmp/f.ttf"])]


def test_qml_drop_area_groups_and_overlay():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "signal groupsDropped(var groups)" in s
    assert "root.groupsDropped(hit.groups)" in s
    assert "byKind[fileKind]" in s
    # 覆盖层并排图标 + 总个数角标 + 逐组读屏名
    assert "model: root._dragKinds" in s
    assert "root._kindIcon(modelData)" in s
    assert "Accessible.name: root._dragAccessibleName()" in s
    assert "将预览 %1 个快照" in s  # ADR-860 读屏报个数


def test_qml_drop_import_group_queue():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert "onGroupsDropped: function(groups)" in s
    assert "function routeGroups(groups)" in s
    assert "function routeFiles(urls, kind)" in s
    # 组序字体→快照→文本→repo，自动先行、交互殿后（ADR-863）
    assert 'var priority = ["font", "snapshot", "text", "repo"];' in s
    # 快照等结果信号推进 + 超时兜底 + 派发被拒不等
    assert "function onCharStatsSyncImported(data)" in s
    assert "function onCharStatsSyncImportFailed(message)" in s
    assert "interval: 60000" in s
    assert "accepted !== true" in s
    # 文本队列排空推进下一组，离开承接页作废排队
    assert "root._runNextGroup();" in s
    assert "root._pendingGroups = [];" in s
    assert "qsTr" not in s


def test_qml_paste_import_groups():
    s = _read("src/qml/shell/MainPasteImport.qml")
    assert 'kind === "mixed"' in s
    assert "root.dropImport.routeGroups(urls)" in s
    assert "var groups = hit && hit.groups ? hit.groups : [];" in s
    assert 'root._route(groups, "mixed")' in s
    # 单文本跟打页直接载文不变
    assert "appBridge.loadTextFromClipboard()" in s
