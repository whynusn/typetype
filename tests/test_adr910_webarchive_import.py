""".webarchive Safari 网页存档抽标题与正文导入（ADR-910）。

盘点：网页存档只认 .mhtml/.mht（ADR-879 明记
.webarchive Safari plist 不认），Safari「存储
为网页存档」的课文全路不认，只能先在 Safari
打开复制。改：同走网页存档展开单点，plist 主
资源与子框架正文抽单个纯文本 .txt 进同一缓存
与文本预览队列，顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；无正文走既有
空包承接面，压缩包内成员不递归。
"""

import plistlib
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _resource(data, mime="text/html", encoding="UTF-8"):
    if isinstance(data, str):
        data = data.encode("utf-8")
    resource = {
        "WebResourceData": data,
        "WebResourceURL": "https://example.com/lesson",
        "WebResourceFrameName": "",
    }
    if mime is not None:
        resource["WebResourceMIMEType"] = mime
    if encoding is not None:
        resource["WebResourceTextEncodingName"] = encoding
    return resource


def _html(body, title="页面标题"):
    return (
        f"<html><head><title>{title}</title>"
        "<style>.x{color:red}</style></head>"
        f"<body>{body}<script>var secret=1;</script></body></html>"
    )


def _archive(main, subresources=(), subframes=(), fmt=plistlib.FMT_BINARY):
    root = {"WebMainResource": main}
    if subresources:
        root["WebSubresources"] = list(subresources)
    if subframes:
        root["WebSubframeArchives"] = list(subframes)
    return plistlib.dumps(root, fmt=fmt)


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def test_webarchive_title_body_resources_skipped(tmp_path):
    doc = tmp_path / "lesson.webarchive"
    doc.write_bytes(
        _archive(
            _resource(_html("<p>正文一段。</p><p>正文二段。</p>")),
            subresources=[
                _resource(".x{color:red}", "text/css"),
                _resource(b"\x89PNG hello", "image/png"),
                _resource("var secret=1;", "application/javascript"),
                # 资源部件里即使是 HTML 也不进正文。
                _resource(_html("<p>资源页不进。</p>")),
            ],
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["lesson.txt"])]
    # 页面标题作首行；样式/图片/脚本资源与
    # 页面内 script/style 不进正文。
    assert _read(groups[0][1][0]) == "页面标题\n正文一段。\n正文二段。\n"


def test_webarchive_xml_plist_form(tmp_path):
    doc = tmp_path / "xml.webarchive"
    doc.write_bytes(
        _archive(_resource(_html("<p>XML 形正文。</p>")), fmt=plistlib.FMT_XML)
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "页面标题\nXML 形正文。\n"


def test_webarchive_subframes_order_nested_duplicate_skipped(tmp_path):
    frame = {"WebMainResource": _resource(_html("<p>框架正文。</p>", "框架"))}
    nested = {
        "WebMainResource": _resource(_html("<p>外层框架。</p>", "外层")),
        "WebSubframeArchives": [
            {"WebMainResource": _resource(_html("<p>内层框架。</p>", "内层"))}
        ],
    }
    doc = tmp_path / "frames.webarchive"
    doc.write_bytes(
        _archive(
            _resource(_html("<p>主文档正文。</p>")),
            subframes=[frame, frame, nested],
        )
    )
    groups = classify_import_urls([doc.as_uri()])
    # 子框架按序随后、嵌套框架照进；逐字相同
    # 的重复框架只留一份，框架标题不作首行。
    assert _read(groups[0][1][0]) == (
        "页面标题\n主文档正文。\n框架正文。\n外层框架。\n内层框架。\n"
    )


def test_webarchive_gbk_encoding_name_and_unknown_fallback(tmp_path):
    gbk_html = (
        "<html><head><title>中文页</title></head><body><p>中文正文。</p></body></html>"
    ).encode("gbk")
    doc = tmp_path / "gbk.webarchive"
    doc.write_bytes(_archive(_resource(gbk_html, encoding="GBK")))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文页\n中文正文。\n"

    meta_html = (
        '<html><head><meta charset="gbk"><title>元信息页</title></head>'
        "<body><p>按声明解码。</p></body></html>"
    ).encode("gbk")
    doc2 = tmp_path / "meta.webarchive"
    doc2.write_bytes(_archive(_resource(meta_html, encoding="x-unknown-encoding")))
    groups = classify_import_urls([doc2.as_uri()])
    # 编码名不认识时回落 meta charset 解。
    assert _read(groups[0][1][0]) == "元信息页\n按声明解码。\n"


def test_webarchive_plain_xhtml_and_missing_mime(tmp_path):
    plain = tmp_path / "plain.webarchive"
    plain.write_bytes(_archive(_resource("纯文本正文。\n第二行。", mime="text/plain")))
    groups = classify_import_urls([plain.as_uri()])
    assert _read(groups[0][1][0]) == "纯文本正文。\n第二行。\n"

    xhtml = tmp_path / "xhtml.webarchive"
    xhtml.write_bytes(
        _archive(
            _resource(
                _html("<p>XHTML 正文。</p>"),
                mime="application/xhtml+xml; charset=utf-8",
            )
        )
    )
    groups = classify_import_urls([xhtml.as_uri()])
    assert _read(groups[0][1][0]) == "页面标题\nXHTML 正文。\n"

    no_mime = tmp_path / "nomime.webarchive"
    no_mime.write_bytes(_archive(_resource(_html("<p>无 MIME 正文。</p>"), mime=None)))
    groups = classify_import_urls([no_mime.as_uri()])
    # 主资源 MIME 缺失按 Safari 主文档作 HTML。
    assert _read(groups[0][1][0]) == "页面标题\n无 MIME 正文。\n"


def test_webarchive_frame_count_and_depth_caps(tmp_path):
    subframes = [
        {"WebMainResource": _resource(_html(f"<p>框架{i}。</p>", "框架"))}
        for i in range(150)
    ]
    doc = tmp_path / "many.webarchive"
    doc.write_bytes(_archive(_resource(_html("<p>主文档。</p>")), subframes=subframes))
    text = _read(classify_import_urls([doc.as_uri()])[0][1][0])
    # 框架总数封顶 100（含主文档）：框架98 是
    # 最后一个进的，框架99 起不进。
    assert "框架98。" in text
    assert "框架99。" not in text

    deep = {"WebMainResource": _resource(_html("<p>最深层。</p>", "深"))}
    for level in range(12):
        deep = {
            "WebMainResource": _resource(_html(f"<p>第{level}层。</p>", "层")),
            "WebSubframeArchives": [deep],
        }
    doc2 = tmp_path / "deep.webarchive"
    doc2.write_bytes(_archive(_resource(_html("<p>主文档。</p>")), subframes=[deep]))
    text = _read(classify_import_urls([doc2.as_uri()])[0][1][0])
    # 嵌套深度封顶：过深的框架正文不进。
    assert "最深层。" not in text


def test_webarchive_bad_empty_missing_return_empty(tmp_path):
    renamed_html = tmp_path / "renamed.webarchive"
    renamed_html.write_bytes(_html("<p>纯网页冒充</p>").encode("utf-8"))
    plain_plist = tmp_path / "plist.webarchive"
    plain_plist.write_bytes(plistlib.dumps({"WebSubresources": []}))
    image_main = tmp_path / "image.webarchive"
    image_main.write_bytes(_archive(_resource(b"\x89PNG", mime="image/png")))
    only_title = tmp_path / "title.webarchive"
    only_title.write_bytes(_archive(_resource(_html(""))))
    truncated = tmp_path / "truncated.webarchive"
    truncated.write_bytes(_archive(_resource(_html("<p>正文</p>")))[:40])
    for doc in (renamed_html, plain_plist, image_main, only_title, truncated):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.webarchive").as_uri()]) == []


def test_webarchive_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    (folder / "02-page.webarchive").write_bytes(
        _archive(_resource(_html("<p>存档正文</p>")))
    )
    (folder / "03-bad.webarchive").write_bytes(b"not a plist")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏存档静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-page.txt", "04-尾.txt"])]


def test_folder_plus_same_webarchive_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = folder / "page.webarchive"
    doc.write_bytes(_archive(_resource(_html("<p>正文</p>"))))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["page.txt"])]


def test_webarchive_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.webarchive", _archive(_resource(_html("<p>正文</p>"))))
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_webarchive_uppercase_suffix(tmp_path):
    doc = tmp_path / "PAGE.WEBARCHIVE"
    doc.write_bytes(_archive(_resource(_html("<p>大写后缀正文。</p>"))))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "页面标题\n大写后缀正文。\n"


def test_cli_webarchive_accepted_bad_and_cap(tmp_path):
    doc = tmp_path / "a.webarchive"
    doc.write_bytes(_archive(_resource(_html("<p>正文</p>"))))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".webarchive" in usage_text("0.0.0")

    bad = tmp_path / "bad.webarchive"
    bad.write_bytes(b"not a plist")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "网页存档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个网页存档" in decision.stderr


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


def test_text_dialog_webarchive_expands_and_filter_lists_it(tmp_path):
    doc = tmp_path / "a.webarchive"
    doc.write_bytes(_archive(_resource(_html("<p>正文</p>"))))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.webarchive" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选网页存档不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_webarchive(tmp_path):
    doc = tmp_path / "a.webarchive"
    doc.write_bytes(_archive(_resource(_html("<p>正文</p>"))))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
