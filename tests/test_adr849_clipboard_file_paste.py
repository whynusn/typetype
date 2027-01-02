"""Ctrl+V 粘贴本地文本文件载文（ADR-849）。

文件管理器复制 .txt 后 Ctrl+V 此前只读 text/plain——路径串
被当正文载入打字区（或报无文本）。剪贴板含 file:// 时按
文件载文：第一个可认文本文件（.txt/.md/.markdown，与导入
对话框/拖放同口径）读内容载入、来源标签记文件名；只有
不可认文件时明说拒绝，绝不把路径当正文。无 file:// 走
原文本路不变。
"""

from pathlib import Path

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.integration import wayland_clipboard_reader as wl_mod
from src.backend.integration.wayland_clipboard_reader import WaylandClipboardReader
from src.backend.utils.subprocess_output import BoundedResult

ROOT = Path(__file__).resolve().parents[1]


class FakeClipboard:
    def __init__(self, text="", urls=None):
        self._text = text
        self._urls = urls

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def _usecase(clipboard):
    return LoadTextUseCase(text_gateway=None, clipboard_reader=clipboard)


def _file_url(path):
    # as_uri 三平台同口径；pathname2url 在 Windows 返回 ///C:/...
    # 再拼 file:// 成五斜杠非法 URL（ADR-893 Windows CI 实测）
    return Path(path).as_uri()


def test_paste_txt_file_loads_content_not_path(tmp_path):
    article = tmp_path / "文章.txt"
    article.write_text("春眠不觉晓，处处闻啼鸟。", encoding="utf-8")
    clip = FakeClipboard(text=str(article), urls=[_file_url(article)])
    result = _usecase(clip).load_from_clipboard()
    assert result.success is True
    assert result.text == "春眠不觉晓，处处闻啼鸟。"
    assert result.source_label == "文章.txt"
    assert result.text_id is None


def test_paste_md_and_uppercase_suffix_recognized(tmp_path):
    note = tmp_path / "NOTE.MD"
    note.write_text("# 标题\n正文", encoding="utf-8")
    result = _usecase(FakeClipboard(urls=[_file_url(note)])).load_from_clipboard()
    assert result.success is True
    assert "正文" in result.text
    assert result.source_label == "NOTE.MD"


def test_paste_first_recognized_file_wins(tmp_path):
    image = tmp_path / "图.png"
    image.write_bytes(b"\x89PNG")
    article = tmp_path / "a.txt"
    article.write_text("正文内容", encoding="utf-8")
    clip = FakeClipboard(urls=[_file_url(image), _file_url(article)])
    result = _usecase(clip).load_from_clipboard()
    assert result.success is True
    assert result.text == "正文内容"


def test_paste_only_unrecognized_file_rejected_not_path(tmp_path):
    font = tmp_path / "msyh.ttc"
    font.write_bytes(b"ttcf" + b"\x00" * 32)
    clip = FakeClipboard(text=str(font), urls=[_file_url(font)])
    result = _usecase(clip).load_from_clipboard()
    assert result.success is False
    assert result.text == ""
    assert "不是可载入的文本文件" in result.error_message


def test_paste_missing_or_empty_file_fails_cleanly(tmp_path):
    missing = tmp_path / "gone.txt"
    result = _usecase(FakeClipboard(urls=[_file_url(missing)])).load_from_clipboard()
    assert result.success is False
    assert "无法读取" in result.error_message

    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    result = _usecase(FakeClipboard(urls=[_file_url(empty)])).load_from_clipboard()
    assert result.success is False
    assert "为空" in result.error_message


def test_paste_gb18030_file_decoded_like_local_text(tmp_path):
    article = tmp_path / "旧文.txt"
    article.write_bytes("中文跟打练习".encode("gb18030"))
    result = _usecase(FakeClipboard(urls=[_file_url(article)])).load_from_clipboard()
    assert result.success is True
    assert result.text == "中文跟打练习"


def test_plain_text_and_link_copy_unchanged():
    # 无 file://：纯文本照旧，http 链接复制照旧读 text。
    result = _usecase(
        FakeClipboard(text="直接粘贴的正文", urls=[])
    ).load_from_clipboard()
    assert result.success is True
    assert result.text == "直接粘贴的正文"
    assert result.source_label == "剪贴板"

    result = _usecase(
        FakeClipboard(text="链接标题", urls=["https://example.com/a.txt"])
    ).load_from_clipboard()
    assert result.success is True
    assert result.text == "链接标题"


def test_reader_without_urls_or_poisoned_urls_falls_back_to_text():
    class LegacyClipboard:
        def text(self):
            return "旧 reader 正文"

    result = _usecase(LegacyClipboard()).load_from_clipboard()
    assert result.success is True
    assert result.text == "旧 reader 正文"

    for poisoned in ("file:///tmp/a.txt", [123, None], None):
        result = _usecase(
            FakeClipboard(text="正文", urls=poisoned)
        ).load_from_clipboard()
        assert result.success is True
        assert result.text == "正文"


def test_wayland_reader_urls_via_wl_paste(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return BoundedResult(
            0, b"# comment\r\nfile:///tmp/a%20b.txt\r\nfile:///tmp/c.md\r\n", b""
        )

    monkeypatch.setattr(wl_mod, "run_bounded", fake_run)
    reader = WaylandClipboardReader(None, wayland_display="wayland-1")
    assert reader.urls() == ["file:///tmp/a%20b.txt", "file:///tmp/c.md"]
    assert calls[0][0] == ["wl-paste", "--type", "text/uri-list"]
    assert calls[0][1]["stdout_limit"] == wl_mod.CLIPBOARD_URLS_MAX_BYTES


def test_wayland_reader_urls_fall_back_to_qt_mime(monkeypatch):
    monkeypatch.setattr(
        wl_mod, "run_bounded", lambda *a, **k: BoundedResult(1, b"", b"err")
    )

    class FakeUrl:
        def __init__(self, value):
            self._value = value

        def toString(self):  # noqa: N802 - Qt API 形态
            return self._value

    class FakeMime:
        def hasUrls(self):  # noqa: N802
            return True

        def urls(self):
            return [FakeUrl("file:///tmp/a.txt")]

    class FakeQtClipboard:
        def mimeData(self):  # noqa: N802
            return FakeMime()

        def text(self):
            return "/tmp/a.txt"

    reader = WaylandClipboardReader(FakeQtClipboard(), wayland_display="wayland-1")
    assert reader.urls() == ["file:///tmp/a.txt"]

    # 无 Qt 剪贴板 / mime 毒化一律回空，不抛。
    assert WaylandClipboardReader(None, wayland_display="").urls() == []

    class BrokenClipboard:
        def mimeData(self):  # noqa: N802
            raise RuntimeError("boom")

    assert WaylandClipboardReader(BrokenClipboard(), wayland_display="").urls() == []


def test_suffixes_same_as_dialog_and_drop():
    usecase_src = (
        ROOT / "src/backend/application/usecases/load_text_usecase.py"
    ).read_text(encoding="utf-8")
    assert '_CLIPBOARD_TEXT_SUFFIXES = (".txt", ".md", ".markdown")' in usecase_src
    bridge_src = (ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert (
        '"文本文件 (*.txt *.md *.markdown *.epub *.docx *.docm *.dotx *.dotm *.odt *.ott *.pptx *.pptm *.potx *.potm *.ppsx *.ppsm *.odp *.otp *.xlsx *.xlsm *.xltx *.xltm *.ods *.ots *.odg *.otg *.fodt *.fodp *.fods *.fodg *.sxw *.stw *.sxg *.sxc *.stc *.sxi *.sti *.sxd *.std *.html *.htm *.xhtml *.rtf *.pdf *.srt *.vtt *.ass *.ssa *.ttml *.dfxp *.sbv *.smi *.sami *.lrc *.csv *.tsv *.eml *.mbox *.fb2 *.mhtml *.mht *.webarchive *.ipynb *.xmind *.mm *.opml *.po *.pot *.bib *.ris *.nbib *.ics *.ical *.vcf *.vcard *.tex *.org *.rst *.adoc *.asciidoc *.fountain *.fdx *.mid *.midi *.kar *.ofd *.mobi *.azw *.azw3 *.prc *.xliff *.xlf *.sdlxliff *.tmx *.rss *.atom *.rdf *.enex *.xps *.oxps *.apkg *.colpkg *.doc *.dot *.xls *.xlt *.ppt *.pps *.msg *.vsdx *.vsdm *.vstx *.vstm *.vssx *.vssm *.drawio *.dio *.excalidraw *.svg *.svgz *.dxf *.kml *.kmz *.gpx *.m3u *.m3u8 *.pls *.cue *.xspf *.asx *.wax *.wvx *.wmx *.musicxml *.mxl *.mscz *.mscx *.resx *.strings *.arb *.ftl *.mo *.ps *.eps *.epsf *.mp3 *.flac *.ogg *.oga *.opus *.spx *.m4a *.m4b *.aac *.wav *.wave *.aif *.aiff *.aifc *.wma *.ape *.mpc *.wv *.tta *.ofr *.ofs *.tak *.dsf *.dff *.mp4 *.m4v *.mov *.qt *.mkv *.webm *.avi *.divx *.wmv *.asf *.flv *.f4v *.3gp *.3g2 *.jpg *.jpeg *.jpe *.jfif *.png *.gif *.webp *.tif *.tiff *.heic *.heif *.hif *.avif *.jxl *.jp2 *.j2k *.psd *.psb *.dng *.cr2 *.nef *.nrw *.arw *.srf *.sr2 *.pef *.srw *.orf *.rw2 *.raf *.obj *.stl *.ply *.gltf *.glb *.dae *.3mf *.amf *.x3d *.wrl *.vrml *.step *.stp *.iges *.igs *.ifc *.3ds *.lwo *.usda *.usdz *.sketch *.xd *.bmml *.canvas *.tldr *.sqlite *.sqlite3 *.db *.xml *.jsonl *.ndjson *.yaml *.yml *.toml *.ini *.cfg *.plist *.properties *.desktop *.directory *.reg *.inf *.service *.mdx *.ifo *.dsl *.dsl.dz *.index *.xdxf *.xdxf.dz *.tbx *.tei *.dita *.ditamap *.nxml *.dbk *.abw *.zabw *.graphml *.ged *.geojson *.topojson *.osm *.gml *.dbf *.tcx *.hwpx *.sla *.scd *.kra *.krz *.kicad_sch *.kicad_pcb *.kicad_sym *.kicad_mod *.fcstd *.xcf *.idml *.ai *.ait *.mmap *.mmat *.xmmap *.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz *.md.gz *.markdown.gz *.txt.bz2 *.md.bz2 *.markdown.bz2 *.txt.xz *.md.xz *.markdown.xz *.txt.Z *.md.Z *.markdown.Z *.txt.lzma *.md.lzma *.markdown.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"'
        in bridge_src
    )
    assert 'self._dropped_file_path(url, (".txt", ".md", ".markdown"))' in bridge_src
