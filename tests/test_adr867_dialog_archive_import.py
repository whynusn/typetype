"""ADR-867：文本/字体/快照导入对话框认压缩包，与拖放同口径。

盘点：ADR-865/866 后拖放/粘贴/命令行/转发都认 .zip 与 tar
家族展开，唯独三个导入文件对话框过滤器只列本类后缀——
压缩包在对话框里根本选不中（灰掉），只能先解压或改拖放。
改：三对话框过滤器加压缩包后缀，选中经分类单点展开、只
取本类（上下文不串），封顶与队列/批量口径不变；坏包/空
包/包内无本类走各对话框既有失败信号明说，不静默。恢复
（整表替换）与字提示（单方案替换）对话框不认压缩包。
"""

import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.import_expand import file_url_to_path

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "src/backend/presentation/bridge.py"
ARCHIVE_PATTERNS = "*.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma"


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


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


def _capture(bridge, signal_name):
    emitted = []
    getattr(bridge, signal_name).connect(lambda *a: emitted.append(a))
    return emitted


def _make_zip(path, members):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return str(path)


# ---- 文本对话框 ----


def test_text_dialog_zip_expands_into_queue(tmp_path):
    archive = _make_zip(
        tmp_path / "texts.zip",
        {"b.txt": "乙\n", "a.txt": "甲\n", "font.ttf": b"f", "note.png": b"p"},
    )
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")
    loaded = _capture(bridge, "textFileLoaded")

    bridge.openTextFileDialog()

    assert (
        _FakeFileDialog.filters
        == [
            f"文本文件 (*.txt *.md *.markdown *.epub *.docx *.docm *.dotx *.dotm *.odt *.ott *.pptx *.pptm *.potx *.potm *.ppsx *.ppsm *.odp *.otp *.xlsx *.xlsm *.xltx *.xltm *.ods *.ots *.odg *.otg *.fodt *.fodp *.fods *.fodg *.sxw *.stw *.sxg *.sxc *.stc *.sxi *.sti *.sxd *.std *.html *.htm *.xhtml *.rtf *.pdf *.srt *.vtt *.ass *.ssa *.ttml *.dfxp *.sbv *.smi *.sami *.lrc *.csv *.tsv *.eml *.mbox *.fb2 *.mhtml *.mht *.webarchive *.ipynb *.xmind *.mm *.opml *.po *.pot *.bib *.ris *.nbib *.ics *.ical *.vcf *.vcard *.tex *.org *.rst *.adoc *.asciidoc *.fountain *.fdx *.mid *.midi *.kar *.ofd *.mobi *.azw *.azw3 *.prc *.xliff *.xlf *.sdlxliff *.tmx *.rss *.atom *.rdf *.enex *.xps *.oxps *.apkg *.colpkg *.doc *.dot *.xls *.xlt *.ppt *.pps *.msg *.vsdx *.vsdm *.vstx *.vstm *.vssx *.vssm *.drawio *.dio *.excalidraw *.svg *.svgz *.dxf *.kml *.kmz *.gpx *.m3u *.m3u8 *.pls *.cue *.xspf *.asx *.wax *.wvx *.wmx *.musicxml *.mxl *.mscz *.mscx *.resx *.strings *.arb *.ftl *.mo *.ps *.eps *.epsf *.mp3 *.flac *.ogg *.oga *.opus *.spx *.m4a *.m4b *.aac *.wav *.wave *.aif *.aiff *.aifc *.wma *.ape *.mpc *.wv *.tta *.ofr *.ofs *.tak *.dsf *.dff *.mp4 *.m4v *.mov *.qt *.mkv *.webm *.avi *.divx *.wmv *.asf *.flv *.f4v *.3gp *.3g2 *.jpg *.jpeg *.jpe *.jfif *.png *.gif *.webp *.tif *.tiff *.heic *.heif *.hif *.avif *.jxl *.jp2 *.j2k *.psd *.psb *.dng *.cr2 *.nef *.nrw *.arw *.srf *.sr2 *.pef *.srw *.orf *.rw2 *.raf *.obj *.stl *.ply *.gltf *.glb *.dae *.3mf *.amf *.x3d *.wrl *.vrml *.step *.stp *.iges *.igs *.ifc *.3ds *.lwo *.usda *.usdz *.sketch *.xd *.bmml *.canvas *.tldr *.sqlite *.sqlite3 *.db *.xml *.jsonl *.ndjson *.yaml *.yml *.toml *.ini *.cfg *.plist *.properties *.desktop *.directory *.reg *.inf *.service *.mdx *.ifo *.dsl *.dsl.dz *.index *.xdxf *.xdxf.dz *.tbx *.tei *.dita *.ditamap *.nxml *.dbk *.abw *.zabw *.graphml *.ged *.geojson *.topojson *.osm *.gml *.dbf *.tcx *.hwpx *.sla *.scd *.kra *.krz *.kicad_sch *.kicad_pcb *.kicad_sym *.kicad_mod *.fcstd *.xcf *.idml *.ai *.ait *.mmap *.mmat *.xmmap *.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz *.md.gz *.markdown.gz *.txt.bz2 *.md.bz2 *.markdown.bz2 *.txt.xz *.md.xz *.markdown.xz *.txt.Z *.md.Z *.markdown.Z *.txt.lzma *.md.lzma *.markdown.lzma {ARCHIVE_PATTERNS})"  # ADR-868
        ]
    )
    assert loaded == []  # 包内两份文本进队列逐个预览，不直发单份
    assert len(requested) == 1
    urls = requested[0][0]
    assert [Path(file_url_to_path(u) or u).name for u in urls] == ["a.txt", "b.txt"]


def test_text_dialog_single_member_keeps_preview_flow(tmp_path):
    with tarfile.open(tmp_path / "one.tgz", "w:gz") as tf:
        member = tmp_path / "only.txt"
        member.write_text("第一行\n", encoding="utf-8")
        tf.add(member, arcname="only.txt")
    _FakeFileDialog.files_value = [str(tmp_path / "one.tgz")]
    bridge = _build_bridge()
    loaded = _capture(bridge, "textFileLoaded")
    path_loaded = _capture(bridge, "textFilePathLoaded")

    bridge.openTextFileDialog()

    assert loaded == [("第一行",)]
    assert Path(path_loaded[0][0]).name == "only.txt"


def test_text_dialog_mixed_direct_and_archive_order(tmp_path):
    direct = tmp_path / "direct.txt"
    direct.write_text("直\n", encoding="utf-8")
    archive = _make_zip(tmp_path / "pack.zip", {"inner.md": "内\n"})
    _FakeFileDialog.files_value = [archive, str(direct)]
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")

    bridge.openTextFileDialog()

    names = [Path(file_url_to_path(u) or u).name for u in requested[0][0]]
    assert names == ["inner.md", "direct.txt"]  # 展开成员占压缩包的位置


def test_text_dialog_archive_without_text_fails_loudly(tmp_path):
    archive = _make_zip(tmp_path / "fonts.zip", {"a.ttf": b"f"})
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()
    loaded = _capture(bridge, "textFileLoaded")
    path_loaded = _capture(bridge, "textFilePathLoaded")
    requested = _capture(bridge, "openTextFilesRequested")

    bridge.openTextFileDialog()

    assert requested == []
    assert loaded == [("",)]  # 空预览对 → 页面弹导入失败，不静默
    assert path_loaded == [("",)]


def test_text_dialog_bad_archive_fails_loudly(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    _FakeFileDialog.files_value = [str(bad)]
    bridge = _build_bridge()
    loaded = _capture(bridge, "textFileLoaded")

    bridge.openTextFileDialog()

    assert loaded == [("",)]


# ---- 字体对话框 ----


def test_font_dialog_zip_expands_fonts_only(tmp_path):
    archive = _make_zip(
        tmp_path / "fonts.zip",
        {"a.ttf": b"a", "b.otf": b"b", "readme.txt": "说明\n"},
    )
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()

    bridge.openFontFileDialog()

    assert (
        _FakeFileDialog.filters
        == [
            f"字体文件 (*.ttf *.otf *.ttc *.ttf.gz *.otf.gz *.ttc.gz *.ttf.bz2 *.otf.bz2 *.ttc.bz2 *.ttf.xz *.otf.xz *.ttc.xz *.ttf.Z *.otf.Z *.ttc.Z *.ttf.lzma *.otf.lzma *.ttc.lzma {ARCHIVE_PATTERNS})"  # ADR-868
        ]
    )
    bridge._font_adapter.addFonts.assert_called_once()
    paths = bridge._font_adapter.addFonts.call_args[0][0]
    assert [Path(p).name for p in paths] == ["a.ttf", "b.otf"]
    bridge._font_adapter.addFont.assert_not_called()


def test_font_dialog_archive_without_font_fails_loudly(tmp_path):
    archive = _make_zip(tmp_path / "texts.zip", {"a.txt": "甲\n"})
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()
    added = _capture(bridge, "fontAdded")

    bridge.openFontFileDialog()

    bridge._font_adapter.addFonts.assert_not_called()
    assert added == [(False, "压缩包里没有可导入的字体文件")]


# ---- 快照导入对话框 ----


def test_snapshot_dialog_zip_expands_batch(tmp_path):
    archive = _make_zip(
        tmp_path / "snaps.zip",
        {"s1.json": "{}", "s2.json": "{}", "a.txt": "甲\n"},
    )
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(True) is True

    assert _FakeFileDialog.filters == [  # ADR-868 单文件压缩后缀
        f"快照 JSON (*.json *.json.gz *.json.bz2 *.json.xz *.json.Z *.json.lzma {ARCHIVE_PATTERNS})"
    ]
    bridge._char_stats_adapter.importSnapshots.assert_called_once()
    paths, dry_run = bridge._char_stats_adapter.importSnapshots.call_args[0]
    assert [Path(p).name for p in paths] == ["s1.json", "s2.json"]
    assert dry_run is True
    bridge._char_stats_adapter.importSnapshot.assert_not_called()


def test_snapshot_dialog_archive_without_snapshot_fails_loudly(tmp_path):
    archive = _make_zip(tmp_path / "texts.zip", {"a.txt": "甲\n"})
    _FakeFileDialog.files_value = [archive]
    bridge = _build_bridge()
    failed = _capture(bridge, "charStatsSyncImportFailed")

    # 返回 True：失败信号清 busy（ADR-459），不让转圈卡住。
    assert bridge.importCharStatsSnapshot(False) is True

    assert failed == [("压缩包里没有可导入的快照文件",)]
    bridge._char_stats_adapter.importSnapshot.assert_not_called()
    bridge._char_stats_adapter.importSnapshots.assert_not_called()


def test_snapshot_dialog_direct_files_unchanged():
    _FakeFileDialog.files_value = ["/tmp/a.json", "/tmp/b.json"]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(False) is True

    # 直选文件经 absolute().as_posix() 归一后下发（Windows 上
    # "/tmp/a.json" 变 "D:/tmp/a.json"，ADR-894）；内容不展开不变
    bridge._char_stats_adapter.importSnapshots.assert_called_once_with(
        [Path(f).absolute().as_posix() for f in ("/tmp/a.json", "/tmp/b.json")],
        False,
    )


# ---- 替换语义对话框不认压缩包（静态契约）----


def test_replace_semantics_dialogs_have_no_archive_filter():
    code = BRIDGE.read_text(encoding="utf-8")
    for func in (
        "def restoreCharStatsSnapshot(",
        "def openZitiFileDialog(",
    ):
        seg = code[code.index(func) :]
        seg = seg[: seg.index("\n    @Slot", 10)]
        assert "*.zip" not in seg, func


# ---- 空选（exec 成功但无文件）保持静默（ADR-585/577 口径）----


def test_empty_selection_stays_silent():
    _FakeFileDialog.files_value = []
    bridge = _build_bridge()
    loaded = _capture(bridge, "textFileLoaded")
    added = _capture(bridge, "fontAdded")
    failed = _capture(bridge, "charStatsSyncImportFailed")

    bridge.openTextFileDialog()
    bridge.openFontFileDialog()
    assert bridge.importCharStatsSnapshot(True) is False

    assert loaded == []
    assert added == []
    assert failed == []
