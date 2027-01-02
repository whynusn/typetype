"""HWPX 文档导入（ADR-954）。

盘点：.hwpx 是 Hancom Hangul 的
OWPML 文档（韩国办公软件的开放格
式，zip 容器），全路不认——正文
段落与表格只能在 Hangul 里逐段复
制。改：zip+XML 解析抽取
（content.hpf 题名先行、节序以
spine 为准，section 的 hp:p/hp:t
段落、表格行制表符连格、题注与
图形文字照收，韩文词间空格保
留；样式/预览截断文本/页眉页
脚/脚注尾注/公式脚本/控件参数
不进），抽单个纯文本 .txt 进同一
缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文
件夹内成员都认；包内无 section/
只有题名不认，压缩包内成员不递
归。测试数据手写 HWPX（与真实文
件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_HS = 'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"'
_HP = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'


def _section(body):
    return f'<?xml version="1.0" encoding="UTF-8"?><hs:sec {_HS} {_HP}>{body}</hs:sec>'


def _para(text):
    return f"<hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p>"


def _hpf(title, items):
    manifest = "".join(
        f'<opf:item id="{item_id}" href="{href}" media-type="application/xml"/>'
        for item_id, href in items
    )
    spine = "".join(f'<opf:itemref idref="{item_id}"/>' for item_id, _ in items)
    return (
        '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/">'
        f"<opf:metadata><opf:title>{title}</opf:title>"
        '<opf:meta name="creator" content="text">홍길동</opf:meta>'
        "</opf:metadata>"
        f"<opf:manifest>{manifest}</opf:manifest>"
        f"<opf:spine>{spine}</opf:spine></opf:package>"
    )


def _write_hwpx(path, members):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


_BASIC_MEMBERS = {
    "mimetype": "application/hwp+zip",
    "Contents/content.hpf": _hpf(
        "한글 문서 제목",
        [("header", "header.xml"), ("section0", "section0.xml")],
    ),
    "Contents/header.xml": "<hh:head>스타일 정의</hh:head>",
    "Contents/section0.xml": _section(
        _para("첫 번째 문단입니다") + "<hp:p><hp:run><hp:t>둘째 </hp:t></hp:run>"
        "<hp:run><hp:t>문단</hp:t><hp:lineBreak/>"
        "<hp:t>줄바꿈 뒤</hp:t><hp:tab/><hp:t>탭 뒤</hp:t></hp:run></hp:p>"
    ),
    "Preview/PrvText.txt": "미리보기 잘린 텍스트",
}
_BASIC_LINES = ["한글 문서 제목", "첫 번째 문단입니다", "둘째 문단", "줄바꿈 뒤\t탭 뒤"]


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_title_and_paragraphs(tmp_path):
    path = _write_hwpx(tmp_path / "a.hwpx", _BASIC_MEMBERS)
    assert _lines(path) == _BASIC_LINES


def test_spine_order_wins_over_section_numbers(tmp_path):
    members = {
        "Contents/content.hpf": _hpf(
            "",
            [("s1", "section1.xml"), ("s0", "section0.xml")],
        ),
        "Contents/section0.xml": _section(_para("번호로는 앞")),
        "Contents/section1.xml": _section(_para("읽기 순서로는 앞")),
    }
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["읽기 순서로는 앞", "번호로는 앞"]


def test_fallback_natural_order_without_hpf(tmp_path):
    members = {
        "Contents/section10.xml": _section(_para("열째 절")),
        "Contents/section2.xml": _section(_para("둘째 절")),
        "Contents/section0.xml": _section(_para("첫째 절")),
    }
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["첫째 절", "둘째 절", "열째 절"]


def test_table_caption_and_empty_cells(tmp_path):
    table = (
        "<hp:p><hp:run><hp:tbl>"
        "<hp:caption><hp:subList>" + _para("표 1. 결과") + "</hp:subList></hp:caption>"
        "<hp:tr>"
        "<hp:tc><hp:subList>" + _para("이름") + _para("비고") + "</hp:subList></hp:tc>"
        "<hp:tc><hp:subList>" + _para("값") + "</hp:subList></hp:tc>"
        "</hp:tr>"
        "<hp:tr>"
        "<hp:tc><hp:subList>" + _para("") + "</hp:subList></hp:tc>"
        "<hp:tc><hp:subList>" + _para("빈 칸 뒤") + "</hp:subList></hp:tc>"
        "</hp:tr>"
        "</hp:tbl></hp:run></hp:p>"
    )
    members = {"Contents/section0.xml": _section(_para("표 앞 문단") + table)}
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["표 앞 문단", "표 1. 결과", "이름 비고\t값", "\t빈 칸 뒤"]


def test_shape_text_and_nested_table_in_cell(tmp_path):
    shape = (
        "<hp:p><hp:run><hp:rect><hp:drawText><hp:subList>"
        + _para("도형 안 글자")
        + "</hp:subList></hp:drawText></hp:rect></hp:run></hp:p>"
    )
    nested = (
        "<hp:p><hp:run><hp:tbl><hp:tr><hp:tc><hp:subList>"
        "<hp:p><hp:run><hp:tbl>"
        "<hp:tr><hp:tc><hp:subList>" + _para("안쪽 가") + "</hp:subList></hp:tc>"
        "<hp:tc><hp:subList>" + _para("안쪽 나") + "</hp:subList></hp:tc></hp:tr>"
        "</hp:tbl></hp:run></hp:p>"
        "</hp:subList></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>"
    )
    members = {"Contents/section0.xml": _section(shape + nested)}
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["도형 안 글자", "안쪽 가 안쪽 나"]


def test_header_footer_footnote_equation_ctrl_skipped(tmp_path):
    body = (
        "<hp:p><hp:run>"
        "<hp:secPr><hp:pagePr/></hp:secPr>"
        "<hp:ctrl><hp:header><hp:subList>" + _para("머리말") + "</hp:subList>"
        "</hp:header></hp:ctrl>"
        "<hp:t>본문 문장</hp:t>"
        "<hp:ctrl><hp:footNote><hp:subList>" + _para("각주 내용") + "</hp:subList>"
        "</hp:footNote></hp:ctrl>"
        "<hp:ctrl><hp:fieldBegin><hp:parameters>"
        "<hp:stringParam>https://example.invalid</hp:stringParam>"
        "</hp:parameters></hp:fieldBegin></hp:ctrl>"
        "<hp:equation><hp:script>E = mc^2</hp:script></hp:equation>"
        "</hp:run><hp:linesegarray/></hp:p>"
        "<hp:p><hp:run><hp:ctrl><hp:footer><hp:subList>"
        + _para("꼬리말")
        + "</hp:subList></hp:footer></hp:ctrl></hp:run></hp:p>"
    )
    members = {"Contents/section0.xml": _section(body)}
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["본문 문장"]


def test_uppercase_suffix(tmp_path):
    path = _write_hwpx(tmp_path / "A.HWPX", _BASIC_MEMBERS)
    assert _lines(path) == _BASIC_LINES


def test_garbage_no_section_wrong_root_and_entity_rejected(tmp_path):
    cases = [
        {"Contents/section0.xml": "이것은 문서가 아니다"},
        {"Preview/PrvText.txt": "미리보기만 있다"},
        {"Contents/section0.xml": "<html><body>웹페이지</body></html>"},
        {
            "Contents/section0.xml": (
                '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]>'
                f"<hs:sec {_HS} {_HP}>" + _para("&e;") + "</hs:sec>"
            )
        },
        {"word/document.xml": "<w:document>docx 흉내</w:document>"},
    ]
    for index, members in enumerate(cases):
        path = _write_hwpx(tmp_path / f"bad{index}.hwpx", members)
        assert classify_import_urls([path.as_uri()]) == []
    plain = tmp_path / "plain.hwpx"
    plain.write_bytes("zip이 아니다".encode())
    assert classify_import_urls([plain.as_uri()]) == []


def test_title_only_rejected(tmp_path):
    members = {
        "Contents/content.hpf": _hpf("제목만 있다", [("s0", "section0.xml")]),
        "Contents/section0.xml": _section(_para("")),
    }
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_section_skipped_good_section_kept(tmp_path):
    members = {
        "Contents/section0.xml": "<broken",
        "Contents/section1.xml": _section(_para("살아 있는 절")),
    }
    path = _write_hwpx(tmp_path / "a.hwpx", members)
    assert _lines(path) == ["살아 있는 절"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    hwpx_path = _write_hwpx(folder / "2.hwpx", _BASIC_MEMBERS)
    (folder / "3.hwpx").write_text("문서가 아니다", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), hwpx_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_hwpx_inside_archive_not_recursive(tmp_path):
    inner = tmp_path / "inner.hwpx"
    _write_hwpx(inner, _BASIC_MEMBERS)
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.hwpx", inner.read_bytes())
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    body = "".join(_para(f"문단{i}") for i in range(120_000))
    members = {"Contents/section0.xml": _section(body)}
    path = _write_hwpx(tmp_path / "big.hwpx", members)
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "문단0"
    assert lines[-1] == "문단99999"


def test_cli_hwpx_accepted_bad_and_cap(tmp_path):
    path = _write_hwpx(tmp_path / "a.hwpx", _BASIC_MEMBERS)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "HWPX 文档 .hwpx" in usage_text("0.0.0")

    bad = tmp_path / "bad.hwpx"
    bad.write_text("문서가 아니다", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "HWPX 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个HWPX 文档" in decision.stderr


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


def test_text_dialog_hwpx_expands_and_filter_lists_it(tmp_path):
    path = _write_hwpx(tmp_path / "a.hwpx", _BASIC_MEMBERS)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.geojson *.topojson *.osm *.gml *.dbf *.tcx *.hwpx"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_hwpx(tmp_path):
    path = _write_hwpx(tmp_path / "a.hwpx", _BASIC_MEMBERS)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
