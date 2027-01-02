"""拖入/粘贴文件夹展开导入（ADR-858）。

导入线此前全程只看扩展名：装满文本的文件夹拖入被
entered 拒绝、复制粘贴静默无动作，名为 x.txt 的文件
夹误收成文本预览报错。本轮分类下沉后端单点
（utils.import_expand）：目录判定先于后缀、文件夹递归
展开与直拖文件合并分组封顶，覆盖层角标报实际收下
个数；粘贴同路，文件夹里恰好一个文本跟打页直载。
"""

import os
from pathlib import Path
from types import SimpleNamespace

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.utils.import_expand import classify_import_urls

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _touch(path, text="正文"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_folder_expands_mixed_kinds_depth_and_natural_order(tmp_path):
    folder = tmp_path / "texts.txt"  # 文件夹名带文本后缀也展开
    _touch(folder / "第10章.txt")
    _touch(folder / "第2章.txt")
    _touch(folder / "a.md")
    _touch(folder / "sub" / "b.txt")
    _touch(folder / "f.ttf")
    _touch(folder / "s.json")
    _touch(folder / "x.png")
    groups = classify_import_urls([folder.as_uri()])
    assert groups == [
        (
            "text",
            [
                (folder / "a.md").as_uri(),
                (folder / "第2章.txt").as_uri(),
                (folder / "第10章.txt").as_uri(),
                (folder / "sub" / "b.txt").as_uri(),
            ],
        ),
        ("font", [(folder / "f.ttf").as_uri()]),
        ("snapshot", [(folder / "s.json").as_uri()]),
    ]


def test_folder_skips_hidden_and_symlinks(tmp_path):
    folder = tmp_path / "pack"
    _touch(folder / "keep.txt")
    _touch(folder / ".hidden.txt")
    _touch(folder / ".git" / "config.txt")
    _touch(tmp_path / "outside.txt")
    os.symlink(tmp_path / "outside.txt", folder / "link.txt")
    os.symlink(tmp_path, folder / "linkdir")
    assert classify_import_urls([folder.as_uri()]) == [
        ("text", [(folder / "keep.txt").as_uri()])
    ]


def test_folder_depth_and_scan_budget_bounded(tmp_path):
    folder = tmp_path / "deep"
    _touch(folder / "l1" / "l2" / "l3" / "l4" / "in.txt")
    _touch(folder / "l1" / "l2" / "l3" / "l4" / "l5" / "out.txt")
    groups = classify_import_urls([folder.as_uri()])
    assert groups == [
        ("text", [(folder / "l1" / "l2" / "l3" / "l4" / "in.txt").as_uri()])
    ]


def test_folder_merges_with_direct_files_and_caps(tmp_path):
    folder = tmp_path / "many"
    for i in range(25):
        _touch(folder / f"{i:02d}.txt")
    _touch(folder / "one.json")
    _touch(folder / "two.json")
    direct = _touch(tmp_path / "direct.txt")
    groups = classify_import_urls([direct.as_uri(), folder.as_uri()])
    assert groups[0][0] == "text"
    assert groups[0][1][0] == direct.as_uri()  # 用户排列序在前
    assert len(groups[0][1]) == 20  # 合并后统一封顶
    assert groups[1] == (
        "snapshot",
        [(folder / "one.json").as_uri(), (folder / "two.json").as_uri()],
    )  # ADR-860


def test_expanded_duplicate_of_direct_file_collected_once(tmp_path):
    folder = tmp_path / "pack"
    inside = _touch(folder / "a.txt")
    _touch(folder / "b.txt")
    groups = classify_import_urls([inside.as_uri(), folder.as_uri()])
    assert groups == [("text", [inside.as_uri(), (folder / "b.txt").as_uri()])]
    # 直拖同文件两次仍是两个队列项（ADR-856 口径不变）
    groups = classify_import_urls([inside.as_uri(), inside.as_uri()])
    assert groups == [("text", [inside.as_uri(), inside.as_uri()])]


def test_empty_folder_and_poisoned_input_collect_nothing(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    _touch(empty / "x.png")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls(None) == []
    assert classify_import_urls("file:///tmp/a.txt") == []
    assert classify_import_urls([123, "", "https://example.com/a.txt"]) == []
    # 不存在的路径按后缀照收（预览报错推进，与此前一致）
    assert classify_import_urls(["file:///nonexistent/a.txt"]) == [
        ("text", ["file:///nonexistent/a.txt"])
    ]


class FakeClipboard:
    def __init__(self, text="", urls=None):
        self._text = text
        self._urls = urls

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def test_clipboard_folder_groups_and_single_text_direct_load(tmp_path):
    folder = tmp_path / "pack"
    _touch(folder / "only.txt", "文件夹里的正文")
    usecase = LoadTextUseCase(
        text_gateway=None,
        clipboard_reader=FakeClipboard(urls=[folder.as_uri()]),
    )
    assert usecase.clipboard_import_groups() == [
        ("text", [(folder / "only.txt").as_uri()])
    ]
    result = usecase.load_from_clipboard()
    assert result.success
    assert "文件夹里的正文" in result.text


def test_clipboard_folder_without_text_refuses(tmp_path):
    folder = tmp_path / "fonts"
    _touch(folder / "f.ttf")
    usecase = LoadTextUseCase(
        text_gateway=None,
        clipboard_reader=FakeClipboard(urls=[folder.as_uri()]),
    )
    assert usecase.clipboard_import_groups() == [
        ("font", [(folder / "f.ttf").as_uri()])
    ]
    result = usecase.load_from_clipboard()
    assert not result.success
    assert "不是可载入的文本文件" in result.error_message


def _bridge(classify_result=None):
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    adapter = SimpleNamespace()
    if classify_result is not None:
        adapter.classify_import_urls = lambda urls: classify_result
    bridge._text_adapter = adapter
    return bridge


def test_bridge_classify_import_urls_slot_and_poisoned():
    bridge = _bridge(
        classify_result=[
            ("text", ["file:///tmp/a.txt"]),
            ("bogus", ["file:///tmp/x.txt"]),
            ("font", [123, "file:///tmp/f.ttf"]),
        ]
    )
    assert bridge.classifyImportUrls(["file:///tmp/pack"]) == {
        "kind": "text",
        "urls": ["file:///tmp/a.txt"],
        "groups": [
            {"kind": "text", "urls": ["file:///tmp/a.txt"]},
            {"kind": "font", "urls": ["file:///tmp/f.ttf"]},
        ],
    }
    # 旧适配器无此方法 / 入参毒化一律回空分类，QML 回落
    assert _bridge().classifyImportUrls(["file:///tmp/pack"])["groups"] == []
    assert bridge.classifyImportUrls("file:///tmp/pack")["groups"] == []
    assert bridge.classifyImportUrls([])["groups"] == []


def test_qml_drop_area_delegates_and_caches_entered_hit():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "appBridge.classifyImportUrls(fileUrls)" in s
    assert "function _groupsHit(result)" in s
    # 桥接缺失回落本地后缀判定（ADR-857 分组逻辑保留）
    assert "root._droppableFilesBySuffix(drag)" in s
    assert "byKind[fileKind]" in s
    # entered 判定缓存供 dropped 复用，扫盘只扫一遍
    assert "root._enteredHit = hit;" in s
    assert "root._enteredHit !== null" in s
    assert "root._enteredHit = null;" in s


def test_import_expand_single_point_wiring():
    usecase = _read("src/backend/application/usecases/load_text_usecase.py")
    assert "from ...utils.import_expand import classify_import_urls" in usecase
    assert "return classify_import_urls(self._clipboard_urls())" in usecase
    bridge = _read("src/backend/presentation/bridge.py")
    assert "def classifyImportUrls(self, urls: list) -> dict:" in bridge
    assert "def _validate_import_groups(" in bridge
    # 剪贴板与拖放共用同一校验单点
    assert bridge.count("self._validate_import_groups(") == 3  # ADR-859 命令行同路
