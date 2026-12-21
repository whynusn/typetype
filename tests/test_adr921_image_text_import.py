"""图片内嵌文字导入（ADR-921）。

盘点：音频认内嵌歌词、视频认内嵌字幕，唯
图片文件本身全路不认——EXIF/XMP/IPTC、
PNG 文本块、GIF 注释里人写的标题/说明/
注释/关键词只能在看图软件里逐条复制。改：
只 seek 走容器结构抽文字（标题作首行、说
明/注释/关键词为正文、署名版权作尾行；
相机型号/日期/GPS 不进正文）为单个纯文
本 .txt 进同一缓存与文本预览队列，顶层拖
放/粘贴/命令行/转发、文本对话框、文件夹
内成员都认；无文字走既有空包承接面，压缩
包内成员不递归，像素数据从不读入，不 OCR。
"""

import binascii
import struct
import zipfile
import zlib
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
    path.write_bytes(content)
    return path


def _lines(tmp_path, name, content):
    doc = _write(tmp_path, name, content)
    groups = classify_import_urls([doc.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def _ascii(text):
    return text.encode() + b"\x00"


def _tiff(entries, exif_entries=None, gps_entries=None, magic=42):
    """小端 TIFF：IFD0 + 可选 Exif/GPS 子 IFD。"""
    pointers = []
    if exif_entries is not None:
        pointers.append((34665, "exif"))
    if gps_entries is not None:
        pointers.append((34853, "gps"))
    all_entries = list(entries) + [(tag, 4, b"PTR!") for tag, _ in pointers]
    ifd0_size = 2 + len(all_entries) * 12 + 4
    cursor = 8 + ifd0_size
    sub_offsets = {}
    for _tag, key in pointers:
        sub = exif_entries if key == "exif" else gps_entries
        sub_offsets[key] = cursor
        cursor += 2 + len(sub) * 12 + 4
    data = bytearray()
    data_base = cursor

    def render(items, pointer_values):
        nonlocal data
        out = bytearray(struct.pack("<H", len(items)))
        for tag, field_type, value in items:
            if value == b"PTR!":
                value = struct.pack("<I", pointer_values[tag])
            count = len(value) // {2: 1, 4: 4, 7: 1}[field_type]
            out += struct.pack("<HHI", tag, field_type, count)
            if len(value) <= 4:
                out += value.ljust(4, b"\x00")
            else:
                out += struct.pack("<I", data_base + len(data))
                data += value
                if len(data) % 2:
                    data += b"\x00"
        out += struct.pack("<I", 0)
        return bytes(out)

    pointer_values = {tag: sub_offsets[key] for tag, key in pointers}
    body = render(all_entries, pointer_values)
    if exif_entries is not None:
        body += render(exif_entries, {})
    if gps_entries is not None:
        body += render(gps_entries, {})
    header = b"II" + struct.pack("<HI", magic, 8)
    return header + body + bytes(data)


def _xmp(title="", description="", keywords=(), headline=""):
    subject = "".join(f"<rdf:li>{word}</rdf:li>" for word in keywords)
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">'
        f"<dc:title><rdf:Alt><rdf:li xml:lang='x-default'>"
        f"{title}</rdf:li></rdf:Alt></dc:title>"
        f"<dc:description><rdf:Alt><rdf:li xml:lang='x-default'>"
        f"{description}</rdf:li></rdf:Alt></dc:description>"
        f"<dc:subject><rdf:Bag>{subject}</rdf:Bag></dc:subject>"
        f"<photoshop:Headline>{headline}</photoshop:Headline>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode()


def _iptc(datasets):
    out = bytearray()
    for dataset, text in datasets:
        raw = text if isinstance(text, bytes) else text.encode()
        out += b"\x1c\x02" + bytes([dataset]) + struct.pack(">H", len(raw))
        out += raw
    return bytes(out)


def _jpeg_segment(marker, payload):
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(payload) + 2) + payload


def _jpeg(*segments):
    return (
        b"\xff\xd8"
        + b"".join(segments)
        + _jpeg_segment(0xDA, b"\x00" * 10)
        + b"\x11\x22\x33\xff\xd9"
    )


def _exif_jpeg():
    tiff = _tiff(
        [
            (269, 2, _ascii("西湖清晨")),
            (270, 2, "湖面有雾，远山只剩轮廓。".encode("gbk") + b"\x00"),
            (271, 2, _ascii("CameraMakeSecret")),
            (315, 2, _ascii("王小明")),
            (33432, 2, _ascii("© 王小明")),
            (40094, 7, "西湖;清晨".encode("utf-16-le")),
        ],
        exif_entries=[
            (37510, 7, b"UNICODE\x00" + "拍于断桥边。".encode("utf-16-le")),
        ],
        gps_entries=[(270, 2, _ascii("GPSSECRET"))],
    )
    return _jpeg(_jpeg_segment(0xE1, b"Exif\x00\x00" + tiff))


def test_jpeg_exif_caption_gbk_xp_keywords_and_gps_skipped(tmp_path):
    lines = _lines(tmp_path, "a.jpg", _exif_jpeg())
    assert lines == [
        "西湖清晨",
        "湖面有雾，远山只剩轮廓。",
        "拍于断桥边。",
        "西湖",
        "清晨",
        "王小明",
        "© 王小明",
    ]
    assert "GPSSECRET" not in lines
    assert "CameraMakeSecret" not in lines


def test_jpeg_xmp_iptc_comment_merge_and_dedupe(tmp_path):
    irb_payload = _iptc(
        [(5, "夜市"), (105, "人间烟火"), (120, "摊主正在收摊。"), (25, "夜市")]
    )
    irb = (
        b"8BIM"
        + struct.pack(">H", 0x0404)
        + b"\x00\x00"
        + struct.pack(">I", len(irb_payload))
        + irb_payload
        + (b"\x00" if len(irb_payload) % 2 else b"")
    )
    content = _jpeg(
        _jpeg_segment(
            0xE1,
            b"http://ns.adobe.com/xap/1.0/\x00"
            + _xmp("夜市", "摊主正在收摊。", ["夜市", "小吃"]),
        ),
        _jpeg_segment(0xED, b"Photoshop 3.0\x00" + irb),
        _jpeg_segment(0xFE, "收摊前最后一碗面。".encode()),
    )
    lines = _lines(tmp_path, "a.jpeg", content)
    assert lines == [
        "夜市",
        "人间烟火",
        "摊主正在收摊。",
        "收摊前最后一碗面。",
        "小吃",
    ]


def test_jpeg_extended_xmp_reassembled(tmp_path):
    main = _xmp(title="长卷")
    extended = _xmp(description="扩展包里的说明。")
    half = len(extended) // 2
    guid = b"0123456789ABCDEF0123456789ABCDEF"
    segments = [_jpeg_segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + main)]
    for offset, chunk in ((half, extended[half:]), (0, extended[:half])):
        payload = (
            b"http://ns.adobe.com/xmp/extension/\x00"
            + guid
            + struct.pack(">II", len(extended), offset)
            + chunk
        )
        segments.append(_jpeg_segment(0xE1, payload))
    assert _lines(tmp_path, "a.jpg", _jpeg(*segments)) == [
        "长卷",
        "扩展包里的说明。",
    ]


def test_title_only_and_bad_image_return_empty(tmp_path):
    doc = _write(
        tmp_path,
        "a.jpg",
        _jpeg(
            _jpeg_segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + _xmp("只有标题"))
        ),
    )
    assert classify_import_urls([doc.as_uri()]) == []
    bad = _write(tmp_path, "b.png", b"not an image")
    assert classify_import_urls([bad.as_uri()]) == []


def _png_chunk(chunk_type, payload):
    crc = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
    return (
        struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)
    )


def test_png_text_chunks_and_exif(tmp_path):
    content = b"\x89PNG\r\n\x1a\n"
    content += _png_chunk(b"tEXt", b"Title\x00" + "山间小站".encode())
    content += _png_chunk(
        b"zTXt",
        b"Description\x00\x00" + zlib.compress("列车进站前，站台很安静。".encode()),
    )
    content += _png_chunk(
        b"iTXt",
        b"Comment\x00\x01\x00zh\x00\xe6\xb3\xa8\x00"
        + zlib.compress("国际文本块注释。".encode()),
    )
    content += _png_chunk(
        b"eXIf", _tiff([(270, 2, _ascii("列车进站前，站台很安静。"))])
    )
    content += _png_chunk(b"IDAT", b"\x78\x9c" + b"\x00" * 64)
    content += _png_chunk(b"IEND", b"")
    assert _lines(tmp_path, "a.png", content) == [
        "山间小站",
        "列车进站前，站台很安静。",
        "国际文本块注释。",
    ]


def _gif_sub(payload):
    out = bytearray()
    for start in range(0, len(payload), 255):
        chunk = payload[start : start + 255]
        out.append(len(chunk))
        out += chunk
    out.append(0)
    return bytes(out)


def test_gif_comment_and_xmp_app_extension(tmp_path):
    content = b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0, 0, 0)
    content += b"\x21\xfe" + _gif_sub("动图注释：猫在窗边。".encode())
    content += b"\x21\xff\x0bXMP DataXMP" + _gif_sub(
        _xmp("窗边的猫", "午后阳光落在窗台上。")
    )
    content += b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, 0)
    content += b"\x02" + _gif_sub(b"\x44\x01")
    content += b"\x3b"
    assert _lines(tmp_path, "a.gif", content) == [
        "窗边的猫",
        "午后阳光落在窗台上。",
        "动图注释：猫在窗边。",
    ]


def _riff_chunk(chunk_type, payload):
    return (
        chunk_type
        + struct.pack("<I", len(payload))
        + payload
        + (b"\x00" if len(payload) % 2 else b"")
    )


def test_webp_exif_and_xmp(tmp_path):
    body = b"WEBP"
    body += _riff_chunk(b"VP8 ", b"\x00" * 32)
    body += _riff_chunk(b"EXIF", _tiff([(270, 2, _ascii("海边灯塔"))]))
    body += _riff_chunk(b"XMP ", _xmp("灯塔", "海边灯塔"))
    content = b"RIFF" + struct.pack("<I", len(body)) + body
    assert _lines(tmp_path, "a.webp", content) == ["灯塔", "海边灯塔"]


def test_tiff_and_raw_variants(tmp_path):
    tiff = _tiff(
        [
            (269, 2, _ascii("胶片扫描")),
            (270, 2, _ascii("底片边缘有手写日期。")),
            (700, 7, _xmp(keywords=["胶片"])),
            (33723, 7, _iptc([(120, "底片边缘有手写日期。")])),
        ]
    )
    assert _lines(tmp_path, "a.tif", tiff) == [
        "胶片扫描",
        "底片边缘有手写日期。",
        "胶片",
    ]
    assert _lines(tmp_path, "a.dng", tiff)[0] == "胶片扫描"
    orf = _tiff([(270, 2, _ascii("奥林巴斯说明。"))], magic=0x4F52)
    assert _lines(tmp_path, "a.orf", orf) == ["奥林巴斯说明。"]
    rw2 = _tiff([(270, 2, _ascii("松下说明。"))], magic=0x0055)
    assert _lines(tmp_path, "a.rw2", rw2) == ["松下说明。"]


def test_psd_image_resources(tmp_path):
    iptc = _iptc([(120, "分层文件里的说明。")])
    resources = b""
    for resource_id, payload in (
        (0x0404, iptc),
        (0x0424, _xmp("海报草稿")),
    ):
        resources += (
            b"8BIM"
            + struct.pack(">H", resource_id)
            + b"\x00\x00"
            + struct.pack(">I", len(payload))
            + payload
            + (b"\x00" if len(payload) % 2 else b"")
        )
    header = b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6
    header += struct.pack(">HIIH", 3, 10, 10, 8) + struct.pack(">H", 3)
    content = (
        header
        + struct.pack(">I", 0)
        + struct.pack(">I", len(resources))
        + resources
        + b"\x00" * 32
    )
    assert _lines(tmp_path, "a.psd", content) == [
        "海报草稿",
        "分层文件里的说明。",
    ]


def _box(box_type, payload):
    return struct.pack(">I", len(payload) + 8) + box_type + payload


def test_heic_meta_items_via_iloc(tmp_path):
    exif_item = struct.pack(">I", 0) + _tiff([(270, 2, _ascii("手机照片说明。"))])
    xmp_item = _xmp("手机照片", keywords=["日常"])
    infe_exif = _box(
        b"infe",
        b"\x02\x00\x00\x00" + struct.pack(">HH", 1, 0) + b"Exif" + b"photo\x00",
    )
    infe_xmp = _box(
        b"infe",
        b"\x02\x00\x00\x00"
        + struct.pack(">HH", 2, 0)
        + b"mime"
        + b"xmp\x00application/rdf+xml\x00",
    )
    iinf = _box(
        b"iinf",
        b"\x00\x00\x00\x00" + struct.pack(">H", 2) + infe_exif + infe_xmp,
    )
    ftyp = _box(b"ftyp", b"heic\x00\x00\x00\x00heicmif1")

    def build(_meta_payload):
        # iloc 定长：先以同长占位算 mdat 起点。
        placeholder = _box(b"iloc", b"\x01\x00\x00\x00\x44\x00" + b"\x00" * 34)
        meta = _box(b"meta", b"\x00\x00\x00\x00" + iinf + placeholder)
        mdat_start = len(ftyp) + len(meta) + 8
        iloc_entries = b""
        offset = mdat_start
        for item_id, payload in ((1, exif_item), (2, xmp_item)):
            iloc_entries += struct.pack(">HHH", item_id, 0, 0)
            iloc_entries += struct.pack(">H", 1)
            iloc_entries += struct.pack(">II", offset, len(payload))
            offset += len(payload)
        iloc = _box(
            b"iloc",
            b"\x01\x00\x00\x00\x44\x00" + struct.pack(">H", 2) + iloc_entries,
        )
        return _box(b"meta", b"\x00\x00\x00\x00" + iinf + iloc)

    meta = build(iinf)
    content = ftyp + meta + _box(b"mdat", exif_item + xmp_item)
    assert _lines(tmp_path, "a.heic", content) == [
        "手机照片",
        "手机照片说明。",
        "日常",
    ]


def test_jxl_boxes_and_jp2_uuid_xmp(tmp_path):
    jxl = _box(b"ftyp", b"jxl \x00\x00\x00\x00jxl ")
    jxl += _box(
        b"Exif",
        struct.pack(">I", 0) + _tiff([(270, 2, _ascii("JXL 说明。"))]),
    )
    assert _lines(tmp_path, "a.jxl", jxl) == ["JXL 说明。"]
    uuid = bytes.fromhex("be7acfcb97a942e89c71999491e3afac")
    jp2 = _box(b"ftyp", b"jp2 \x00\x00\x00\x00jp2 ")
    jp2 += _box(b"uuid", uuid + _xmp("JP2 标题", "JP2 说明。"))
    assert _lines(tmp_path, "a.jp2", jp2) == ["JP2 标题", "JP2 说明。"]


def test_raf_embedded_jpeg_preview(tmp_path):
    jpeg = _exif_jpeg()
    header = bytearray(128)
    header[:15] = b"FUJIFILMCCD-RAW"
    struct.pack_into(">II", header, 84, 128, len(jpeg))
    lines = _lines(tmp_path, "a.raf", bytes(header) + jpeg)
    assert lines[0] == "西湖清晨"
    assert "湖面有雾，远山只剩轮廓。" in lines


def test_image_uppercase_suffix_and_keywords_only(tmp_path):
    content = _jpeg(
        _jpeg_segment(
            0xE1,
            b"http://ns.adobe.com/xap/1.0/\x00"
            + _xmp(keywords=["只有关键词", "也算文字"]),
        )
    )
    assert _lines(tmp_path, "A.JPG", content) == [
        "只有关键词",
        "也算文字",
    ]


def test_image_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-photo.jpg", _exif_jpeg())
    _write(folder, "03-bad.png", b"bad")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["01-序.txt", "02-photo.txt", "04-尾.txt"])]


def test_folder_plus_same_image_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "photo.jpg", _exif_jpeg())
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["photo.txt"])]


def test_image_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.jpg", _exif_jpeg())
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.jpg")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_image_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.jpg", _exif_jpeg())
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "图片" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.png", b"not image")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "图片里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个图片文件" in decision.stderr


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


def test_text_dialog_image_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.jpg", _exif_jpeg())
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.jpg", "*.png", "*.gif", "*.webp", "*.heic", "*.psd"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_image(tmp_path):
    doc = _write(tmp_path, "a.png", _exif_jpeg())
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
