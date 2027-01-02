"""ADR-847：.md/.markdown 文本导入（对话框与拖放同口径）。

Markdown 本就是纯文本，下游预览/上传落盘对源文件扩展名
无依赖；此前对话框过滤器与拖放都只认 .txt，.md 只能改
扩展名或复制粘贴。本轮三处同改：对话框过滤器、
UploadDropArea 文本判定、桥接 loadDroppedTextFile 后缀集。
标记不剥、原样进预览；无扩展名与 .mdx 不扩。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _bridge_with_capture():
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    captured = []
    bridge._emit_text_file_preview = captured.append
    return bridge, captured


def test_load_dropped_accepts_markdown_urls():
    bridge, captured = _bridge_with_capture()
    assert bridge.loadDroppedTextFile("file:///tmp/notes.md")
    assert captured == ["/tmp/notes.md"]
    assert bridge.loadDroppedTextFile("file:///tmp/long%20form.markdown")
    assert captured[-1] == "/tmp/long form.markdown"
    # 大小写不敏感，与 .TXT 同口径
    assert bridge.loadDroppedTextFile("file:///tmp/README.MD")
    assert captured[-1] == "/tmp/README.MD"
    # .txt 不回归
    assert bridge.loadDroppedTextFile("file:///tmp/a.txt")
    assert captured[-1] == "/tmp/a.txt"


def test_load_dropped_still_rejects_non_text():
    bridge, captured = _bridge_with_capture()
    for bad in (
        "file:///tmp/component.mdx",  # 带 JSX，不是纯文本
        "file:///tmp/doc.pdf",
        "file:///tmp/noext",
        "file:///tmp/a.md.exe",
        "https://example.com/x.md",
    ):
        assert bridge.loadDroppedTextFile(bad) is False
    assert captured == []


def test_dialog_drop_and_bridge_same_suffixes():
    bridge_src = _read("src/backend/presentation/bridge.py")
    assert (
        '"文本文件 (*.txt *.md *.markdown *.epub *.docx *.docm *.dotx *.dotm *.odt *.ott *.pptx *.pptm *.potx *.potm *.ppsx *.ppsm *.odp *.otp *.xlsx *.xlsm *.xltx *.xltm *.ods *.ots *.odg *.otg *.fodt *.fodp *.fods *.fodg *.sxw *.stw *.sxg *.sxc *.stc *.sxi *.sti *.sxd *.std *.html *.htm *.xhtml *.rtf *.pdf *.srt *.vtt *.ass *.ssa *.ttml *.dfxp *.sbv *.smi *.sami *.lrc *.csv *.tsv *.eml *.mbox *.fb2 *.mhtml *.mht *.webarchive *.ipynb *.xmind *.mm *.opml *.po *.pot *.bib *.ris *.nbib *.ics *.ical *.vcf *.vcard *.tex *.org *.rst *.adoc *.asciidoc *.fountain *.fdx *.mid *.midi *.kar *.ofd *.mobi *.azw *.azw3 *.prc *.xliff *.xlf *.sdlxliff *.tmx *.rss *.atom *.rdf *.enex *.xps *.oxps *.apkg *.colpkg *.doc *.dot *.xls *.xlt *.ppt *.pps *.msg *.vsdx *.vsdm *.vstx *.vstm *.vssx *.vssm *.drawio *.dio *.excalidraw *.svg *.svgz *.dxf *.kml *.kmz *.gpx *.m3u *.m3u8 *.pls *.cue *.xspf *.asx *.wax *.wvx *.wmx *.musicxml *.mxl *.mscz *.mscx *.resx *.strings *.arb *.ftl *.mo *.ps *.eps *.epsf *.mp3 *.flac *.ogg *.oga *.opus *.spx *.m4a *.m4b *.aac *.wav *.wave *.aif *.aiff *.aifc *.wma *.ape *.mpc *.wv *.tta *.ofr *.ofs *.tak *.dsf *.dff *.mp4 *.m4v *.mov *.qt *.mkv *.webm *.avi *.divx *.wmv *.asf *.flv *.f4v *.3gp *.3g2 *.jpg *.jpeg *.jpe *.jfif *.png *.gif *.webp *.tif *.tiff *.heic *.heif *.hif *.avif *.jxl *.jp2 *.j2k *.psd *.psb *.dng *.cr2 *.nef *.nrw *.arw *.srf *.sr2 *.pef *.srw *.orf *.rw2 *.raf *.obj *.stl *.ply *.gltf *.glb *.dae *.3mf *.amf *.x3d *.wrl *.vrml *.step *.stp *.iges *.igs *.ifc *.3ds *.lwo *.usda *.usdz *.sketch *.xd *.bmml *.canvas *.tldr *.sqlite *.sqlite3 *.db *.xml *.jsonl *.ndjson *.yaml *.yml *.toml *.ini *.cfg *.plist *.properties *.desktop *.directory *.reg *.inf *.service *.mdx *.ifo *.dsl *.dsl.dz *.index *.xdxf *.xdxf.dz *.tbx *.tei *.dita *.ditamap *.nxml *.dbk *.abw *.zabw *.graphml *.ged *.geojson *.topojson *.osm *.gml *.dbf *.tcx *.hwpx *.sla *.scd *.kra *.krz *.kicad_sch *.kicad_pcb *.kicad_sym *.kicad_mod *.fcstd *.xcf *.idml *.ai *.ait *.mmap *.mmat *.xmmap *.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz *.md.gz *.markdown.gz *.txt.bz2 *.md.bz2 *.markdown.bz2 *.txt.xz *.md.xz *.markdown.xz *.txt.Z *.md.Z *.markdown.Z *.txt.lzma *.md.lzma *.markdown.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"'
        in bridge_src
    )
    assert 'self._dropped_file_path(url, (".txt", ".md", ".markdown"))' in bridge_src
    drop_src = _read("src/qml/upload/UploadDropArea.qml")
    assert r"/\.(txt|md|markdown)$/i" in drop_src
    # kind 仍为 text：图标/分发/只取第一个全不变
    assert 'fileKind = "text"' in drop_src


def test_markdown_preview_shares_dialog_path(tmp_path):
    from types import SimpleNamespace

    from src.backend.presentation.bridge import Bridge

    target = tmp_path / "练习.md"
    target.write_text("# 标题\n正文一行\n", encoding="utf-8")
    loaded, paths = [], []
    fake = SimpleNamespace(
        textFileLoaded=SimpleNamespace(emit=loaded.append),
        textFilePathLoaded=SimpleNamespace(emit=paths.append),
    )
    Bridge._emit_text_file_preview(fake, str(target))
    # 标记原样保留进预览，用户自己决定是否导入
    assert loaded == ["# 标题\n正文一行"]
    assert paths == [str(target)]
