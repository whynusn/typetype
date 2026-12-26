"""设计稿界面文字导入（ADR-923）。

盘点：图表认标签、Visio 认形状文字、3D 模
型认名称说明，唯设计稿文件本身全路不认——
Sketch/XD/Balsamiq 里的界面文案只能在设计
软件里逐条复制。改：有界解析抽文字（页面/
画板名作小节行、界面文字为正文；图层名/
样式/图片数据不进正文，隐藏图层不进）为单
个纯文本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、文件
夹内成员都认；无文字走既有空包承接面，压缩
包内成员不递归。
"""

import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


def _lines(tmp_path, name, content):
    doc = _write(tmp_path, name, content)
    groups = classify_import_urls([doc.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def _zip_bytes(members):
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, content in members.items():
            bundle.writestr(
                name,
                content
                if isinstance(content, (bytes, str))
                else json.dumps(content, ensure_ascii=False),
            )
    return buffer.getvalue()


def _sketch():
    page = {
        "_class": "page",
        "name": "登录流程",
        "layers": [
            {
                "_class": "artboard",
                "name": "登录页",
                "layers": [
                    {
                        "_class": "text",
                        "name": "欢迎回来",
                        "attributedString": {"string": "欢迎回来\n请登录你的账号"},
                    },
                    {
                        "_class": "rectangle",
                        "name": "Rectangle 12",
                        "layers": [],
                    },
                    {
                        "_class": "text",
                        "name": "隐藏文案",
                        "isVisible": False,
                        "attributedString": {"string": "隐藏文案不该出现"},
                    },
                    {
                        "_class": "symbolInstance",
                        "name": "主按钮",
                        "overrides": [
                            {
                                "overrideName": "abc_stringValue",
                                "value": "立即登录",
                            },
                            {
                                "overrideName": "abc_image",
                                "value": "images/avatar.png",
                            },
                        ],
                    },
                ],
            },
            {"_class": "artboard", "name": "Artboard 2", "layers": []},
        ],
    }
    return _zip_bytes(
        {
            "document.json": {"pages": [{"_ref": "pages/p1"}]},
            "pages/p1.json": page,
            "images/avatar.png": b"\x89PNG",
        }
    )


def test_sketch_page_artboard_text_and_overrides(tmp_path):
    assert _lines(tmp_path, "a.sketch", _sketch()) == [
        "登录流程",
        "登录页",
        "欢迎回来",
        "请登录你的账号",
        "立即登录",
    ]


def test_sketch_fallback_page_order_and_dedupe(tmp_path):
    page = {
        "_class": "page",
        "name": "Page 1",
        "layers": [
            {
                "_class": "text",
                "name": "标题",
                "attributedString": {"string": "同一句文案"},
            }
        ],
    }
    content = _zip_bytes({"pages/b.json": page, "pages/a.json": page})
    assert _lines(tmp_path, "a.sketch", content) == ["同一句文案"]


def _xd():
    artwork = {
        "version": "1.0",
        "children": [
            {
                "type": "artboard",
                "name": "首页",
                "children": [
                    {
                        "type": "group",
                        "name": "导航组",
                        "children": [
                            {
                                "type": "text",
                                "name": "站点名",
                                "text": {"rawText": "打字练习站"},
                            }
                        ],
                    },
                    {
                        "type": "text",
                        "name": "隐藏",
                        "visible": False,
                        "text": {"rawText": "隐藏文案不该出现"},
                    },
                ],
            },
            {"type": "artboard", "name": "Artboard – 2", "children": []},
        ],
    }
    resources = {
        "children": [
            {
                "type": "group",
                "name": "组件",
                "children": [
                    {"type": "text", "name": "按钮", "text": {"rawText": "开始练习"}}
                ],
            }
        ]
    }
    return _zip_bytes(
        {
            "manifest": {"name": "站点设计"},
            "artwork/u1/graphics/graphicContent.agc": artwork,
            "resources/graphics/graphicContent.agc": resources,
            "resources/images/hero.png": b"\x89PNG",
        }
    )


def test_xd_artboard_text_and_components(tmp_path):
    assert _lines(tmp_path, "a.xd", _xd()) == ["首页", "打字练习站", "开始练习"]


_BMML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<mockup><controls>"
    "<control><controlProperties><text>欢迎使用%0A请先登录</text>"
    "</controlProperties></control>"
    "<control><controlProperties><text>完成度 50%</text>"
    "</controlProperties></control>"
    "<control><controlProperties><label>记住我</label>"
    "</controlProperties></control>"
    "</controls></mockup>"
)


def test_bmml_control_text_and_percent(tmp_path):
    assert _lines(tmp_path, "a.bmml", _BMML) == [
        "欢迎使用",
        "请先登录",
        "完成度 50%",
        "记住我",
    ]


def test_headings_only_and_bad_design_return_empty(tmp_path):
    headings = _zip_bytes(
        {
            "pages/p1.json": {
                "_class": "page",
                "name": "只有页面名",
                "layers": [{"_class": "artboard", "name": "只有画板名", "layers": []}],
            }
        }
    )
    doc = _write(tmp_path, "a.sketch", headings)
    assert classify_import_urls([doc.as_uri()]) == []
    bad = _write(tmp_path, "bad.xd", "not a zip")
    assert classify_import_urls([bad.as_uri()]) == []
    entity = _write(
        tmp_path,
        "e.bmml",
        '<?xml version="1.0"?><!DOCTYPE mockup [<!ENTITY x "y">]><mockup/>',
    )
    assert classify_import_urls([entity.as_uri()]) == []
    empty = _write(tmp_path, "empty.bmml", "<mockup><controls/></mockup>")
    assert classify_import_urls([empty.as_uri()]) == []


def test_design_uppercase_suffix(tmp_path):
    assert _lines(tmp_path, "A.SKETCH", _sketch())[0] == "登录流程"
    assert _lines(tmp_path, "A.BMML", _BMML)[0] == "欢迎使用"


def test_design_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "designs"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    (folder / "2.sketch").write_bytes(_sketch())
    (folder / "3.xd").write_bytes(b"not a zip")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folder_plus_same_design_dedupes(tmp_path):
    folder = tmp_path / "designs"
    folder.mkdir()
    doc = folder / "a.xd"
    doc.write_bytes(_xd())
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["a.txt"])]


def test_design_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.sketch", _sketch())
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_design_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.sketch", _sketch())
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "设计稿" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.bmml", "<mockup/>")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "设计稿里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个设计稿文件" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_design_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.xd", _xd())
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.sketch", "*.xd", "*.bmml"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_design(tmp_path):
    doc = _write(tmp_path, "a.bmml", _BMML)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
