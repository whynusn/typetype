"""命令行参数预检单点（ADR-753）。

此前 main 不解析任何参数：``--help`` / ``--version`` /
拼错的开关 / 文件路径一律被 QApplication 当未知参数
吞掉，照常播种 114 个文件、拉起 GUI 进事件循环——
终端里查版本的人等到的是一个窗口，脚本里拼错参数
的调用方等到的是一个永不退出的进程，且退出码永远
是「成功启动」，自动化无从察觉。

口径（Qt 导入与任何文件 IO 之前判定）：

- ``-h`` / ``--help``：用法打 stdout，退出 0。
- ``-V`` / ``-v`` / ``--version``：``typetype <版本>``
  打 stdout，退出 0。版本由调用方传入（main 传
  ``APP_VERSION``），本模块不依赖版本源、纯 stdlib。
- Qt 自有开关原样放行给 QApplication（单/双横线、
  ``=`` 形、带值开关消费下一参数）：平台/样式/会话
  等既有启动方式逐字不变，ui_probe 的
  ``-platform offscreen`` 同路。
- 其余未知开关：错误 + 用法打 stderr，退出 2
  （argparse 约定），不播种、不拉 GUI。
- 位置参数收导入文件与文件夹（ADR-854 文本单个、
  ADR-856 多文本队列，ADR-859 扩字体/快照/文件夹
  与拖放同口径）：文本 .txt/.md/.markdown、字体
  .ttf/.otf/.ttc、快照 .json（大小写不敏感，分类
  单点 utils.import_expand），或装有可认文件的文件
  夹（递归展开同拖放）；本地路径或 file:// 地址
  （桌面文件关联 %f/%u/%F/%U 形态）。启动后按拖放
  分组分发：字体批量入库、快照干跑预览、文本逐个
  进导入预览确认，不直接载入跟打。直给文件按类
  封顶明说（文本 20/字体 100/快照 20，ADR-860；
  仓库订阅链接至多 1 个，ADR-863，判定经入口注入的
  ott_sdk 分类器、只预填预览不自动订阅，
  文件夹展开
  封顶同拖放静默截断）；任一参数不存在/特殊文件/
  扩展名不认/空文件夹（无可认文件）/超封顶：退出
  2 明说，不播种——脚本拼错路径立刻知道，不等窗
  口开了才发现没打开。``-``（标准输入约定）明说
  不支持。
- 错误回显的参数先清洗：控制字符（含 ESC 终端
  转义）剥掉、截断 80 字，参数不能借错误信息
  往终端注入转义序列。
- ``-qwindowgeometry`` 巨值窗口剔除（ADR-764）：
  Qt 自有开关此前原样透传，实测
  ``100000x100000`` QPainter 全线失效警告洪泛
  （9 秒约 1.5MB stderr）、``20000x20000`` 与
  ``1000000x10`` 拉起后 SIGTERM 退不掉只能
  SIGKILL（退出 flush 全丢）、``16384x16384``
  退出拖慢数秒；``15360x8640``（4 台 8K 拼接
  跨度）、``16384x8192``、``32768x4096``、
  ``30000x1000`` 均正常。单边 >32768 或面积
  >16384×8192 的一对开关整对剔除并明说警告、
  按默认窗口尺寸继续启动；合法几何、Qt 自己
  忽略的形态（``=`` 形、大写 ``X``、负尺寸、
  只有偏移、解析不了）逐字不动。显式设置
  ``TYPETYPE_KEEP_QT_ARGS=1`` 时整段跳过；
  ``bootstrap()`` 程序化调用不改宿主 argv。
"""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .import_expand import (
    ANKI_SUFFIXES,
    ARCHIVE_SUFFIXES,
    BIBLIOGRAPHY_SUFFIXES,
    CALENDAR_CARD_SUFFIXES,
    ENEX_SUFFIXES,
    EPUB_SUFFIXES,
    FB2_SUFFIXES,
    FEED_SUFFIXES,
    GETTEXT_SUFFIXES,
    LEGACY_OFFICE_SUFFIXES,
    LYRICS_SUFFIXES,
    MAIL_SUFFIXES,
    MARKUP_SUFFIXES,
    MIDI_SUFFIXES,
    MOBI_SUFFIXES,
    MSG_SUFFIXES,
    VISIO_SUFFIXES,
    DIAGRAM_SUFFIXES,
    DXF_SUFFIXES,
    GEO_SUFFIXES,
    PLAYLIST_SUFFIXES,
    SCORE_SUFFIXES,
    LOCALIZATION_SUFFIXES,
    POSTSCRIPT_SUFFIXES,
    AUDIO_SUFFIXES,
    VIDEO_SUFFIXES,
    IMAGE_SUFFIXES,
    MODEL_SUFFIXES,
    DESIGN_SUFFIXES,
    BOARD_SUFFIXES,
    DATABASE_SUFFIXES,
    STRUCTURED_SUFFIXES,
    PLATFORM_SUFFIXES,
    PACKAGE_SUFFIXES,
    ISO_SUFFIXES,
    CAB_SUFFIXES,
    XAR_SUFFIXES,
    SEVENZIP_SUFFIXES,
    AR_CPIO_SUFFIXES,
    MDICT_SUFFIXES,
    STARDICT_SUFFIXES,
    DSL_SUFFIXES,
    DICTD_SUFFIXES,
    XDXF_SUFFIXES,
    TBX_SUFFIXES,
    TEI_SUFFIXES,
    DITA_SUFFIXES,
    JATS_SUFFIXES,
    DOCBOOK_SUFFIXES,
    ABIWORD_SUFFIXES,
    GRAPHML_SUFFIXES,
    GEDCOM_SUFFIXES,
    GEOJSON_SUFFIXES,
    OSM_SUFFIXES,
    GML_SUFFIXES,
    DBF_SUFFIXES,
    TCX_SUFFIXES,
    HWPX_SUFFIXES,
    SCRIBUS_SUFFIXES,
    KRITA_SUFFIXES,
    KICAD_SUFFIXES,
    FREECAD_SUFFIXES,
    GIMP_SUFFIXES,
    IDML_SUFFIXES,
    ILLUSTRATOR_SUFFIXES,
    MMAP_SUFFIXES,
    SMMX_SUFFIXES,
    CXL_SUFFIXES,
    GEXF_SUFFIXES,
    XGMML_SUFFIXES,
    TGF_SUFFIXES,
    GV_SUFFIXES,
    PAJEK_SUFFIXES,
    SIF_SUFFIXES,
    LEDA_SUFFIXES,
    TULIP_SUFFIXES,
    GDF_SUFFIXES,
    DL_SUFFIXES,
    PUML_SUFFIXES,
    MMD_SUFFIXES,
    D2_SUFFIXES,
    BPMN_SUFFIXES,
    DMN_SUFFIXES,
    CMMN_SUFFIXES,
    ARCHIMATE_SUFFIXES,
    XMI_SUFFIXES,
    ECORE_SUFFIXES,
    OWL_SUFFIXES,
    TTL_SUFFIXES,
    JSONLD_SUFFIXES,
    NT_SUFFIXES,
    TRIG_SUFFIXES,
    SPARQL_SUFFIXES,
    GRAPHQL_SUFFIXES,
    PROTO_SUFFIXES,
    THRIFT_SUFFIXES,
    CAPNP_SUFFIXES,
    FBS_SUFFIXES,
    AVRO_SUFFIXES,
    RNG_SUFFIXES,
    SCH_SUFFIXES,
    DTD_SUFFIXES,
    RNC_SUFFIXES,
    YANG_SUFFIXES,
    ASN1_SUFFIXES,
    WSDL_SUFFIXES,
    XPROC_SUFFIXES,
    XQUERY_SUFFIXES,
    SCXML_SUFFIXES,
    VXML_SUFFIXES,
    GRXML_SUFFIXES,
    EMMA_SUFFIXES,
    SMIL_SUFFIXES,
    MATHML_SUFFIXES,
    INKML_SUFFIXES,
    N3_SUFFIXES,
    RIF_SUFFIXES,
    OFN_SUFFIXES,
    OBO_SUFFIXES,
    SHEX_SUFFIXES,
    OMN_SUFFIXES,
    OWX_SUFFIXES,
    CLP_SUFFIXES,
    DRL_SUFFIXES,
    PROLOG_SUFFIXES,
    MZN_SUFFIXES,
    LP_SUFFIXES,
    SMT2_SUFFIXES,
    TPTP_SUFFIXES,
    TLA_SUFFIXES,
    ALS_SUFFIXES,
    PML_SUFFIXES,
    CSP_SUFFIXES,
    LEAN_SUFFIXES,
    COQ_SUFFIXES,
    ISABELLE_SUFFIXES,
    AGDA_SUFFIXES,
    IDRIS_SUFFIXES,
    DAFNY_SUFFIXES,
    FSTAR_SUFFIXES,
    ATS_SUFFIXES,
    PVS_SUFFIXES,
    BPL_SUFFIXES,
    VPR_SUFFIXES,
    MLW_SUFFIXES,
    MAUDE_SUFFIXES,
    K_SUFFIXES,
    B_MACHINE_SUFFIXES,
    VDMSL_SUFFIXES,
    LUSTRE_SUFFIXES,
    XTA_SUFFIXES,
    PNML_SUFFIXES,
    EVENTB_SUFFIXES,
    SPTHY_SUFFIXES,
    PV_SUFFIXES,
    EC_SUFFIXES,
    SPDL_SUFFIXES,
    HLPSL_SUFFIXES,
    VP_SUFFIXES,
    ANB_SUFFIXES,
    CV_SUFFIXES,
    P_SUFFIXES,
    DVE_SUFFIXES,
    TTCN3_SUFFIXES,
    STRL_SUFFIXES,
    SDL_SUFFIXES,
    MSC_SUFFIXES,
    VDMPP_SUFFIXES,
    LOTOS_SUFFIXES,
    CAFEOBJ_SUFFIXES,
    CASL_SUFFIXES,
    RSL_SUFFIXES,
    AADL_SUFFIXES,
    SYSML_SUFFIXES,
    G4_SUFFIXES,
    ABNF_SUFFIXES,
    EBNF_SUFFIXES,
    BNF_SUFFIXES,
    PEG_SUFFIXES,
    LARK_SUFFIXES,
    NEARLEY_SUFFIXES,
    PEGGY_SUFFIXES,
    OHM_SUFFIXES,
    LANGIUM_SUFFIXES,
    XTEXT_SUFFIXES,
    TEXTX_SUFFIXES,
    JAVACC_SUFFIXES,
    CUP_SUFFIXES,
    JFLEX_SUFFIXES,
    BISON_SUFFIXES,
    FLEX_SUFFIXES,
    RE2C_SUFFIXES,
    RAGEL_SUFFIXES,
    GPERF_SUFFIXES,
    MENHIR_SUFFIXES,
    OCAMLLEX_SUFFIXES,
    JISON_SUFFIXES,
    ATG_SUFFIXES,
    SABLECC_SUFFIXES,
    LALRPOP_SUFFIXES,
    BNFC_SUFFIXES,
    SDF3_SUFFIXES,
    RASCAL_SUFFIXES,
    ALEX_SUFFIXES,
    JJTREE_SUFFIXES,
    LEZER_SUFFIXES,
    LEMON_SUFFIXES,
    PEGEN_SUFFIXES,
    MARPA_SUFFIXES,
    PEGEX_SUFFIXES,
    TREETOP_SUFFIXES,
    CITRUS_SUFFIXES,
    JSGF_SUFFIXES,
    FSG_SUFFIXES,
    ARPA_SUFFIXES,
    MLF_SUFFIXES,
    CTM_SUFFIXES,
    STM_SUFFIXES,
    RTTM_SUFFIXES,
    EAF_SUFFIXES,
    EXB_SUFFIXES,
    CHA_SUFFIXES,
    TRS_SUFFIXES,
    ANVIL_SUFFIXES,
    LAB_SUFFIXES,
    TIMIT_SUFFIXES,
    FLEXTEXT_SUFFIXES,
    LIFT_SUFFIXES,
    SFM_SUFFIXES,
    CONLLU_SUFFIXES,
    BRAT_SUFFIXES,
    NAF_SUFFIXES,
    FOLIA_SUFFIXES,
    GATE_SUFFIXES,
    TCF_SUFFIXES,
    CONLL_SUFFIXES,
    MRG_SUFFIXES,
    CONLLX_SUFFIXES,
    CONLL09_SUFFIXES,
    IOB_SUFFIXES,
    BIOES_SUFFIXES,
    CONLLUP_SUFFIXES,
    CONLL03_SUFFIXES,
    CONLL12_SUFFIXES,
    PENMAN_SUFFIXES,
    SDP_SUFFIXES,
    BIO_SUFFIXES,
    BMES_SUFFIXES,
    CONLL02_SUFFIXES,
    M2_SUFFIXES,
    A1A2_SUFFIXES,
    PUBTATOR_SUFFIXES,
    FASTA_SUFFIXES,
    FASTQ_SUFFIXES,
    SAM_SUFFIXES,
    GFF3_SUFFIXES,
    BED_SUFFIXES,
    EMBL_SUFFIXES,
    GFA_SUFFIXES,
    PDB_SUFFIXES,
    XYZ_SUFFIXES,
    MOL_SUFFIXES,
    MOL2_SUFFIXES,
    CIF_SUFFIXES,
    GRO_SUFFIXES,
    PRMTOP_SUFFIXES,
    TOP_SUFFIXES,
    INPCRD_SUFFIXES,
    LAMMPS_SUFFIXES,
    POSCAR_SUFFIXES,
    XSF_SUFFIXES,
    CELL_SUFFIXES,
    PARAM_SUFFIXES,
    FDF_SUFFIXES,
    PSF_SUFFIXES,
    GENBANK_SUFFIXES,
    GTF_SUFFIXES,
    TEXTGRID_SUFFIXES,
    TRN_SUFFIXES,
    UEM_SUFFIXES,
    PEST_SUFFIXES,
    MCRL2_SUFFIXES,
    PRISM_SUFFIXES,
    SMV_SUFFIXES,
    SSML_SUFFIXES,
    XSLT_SUFFIXES,
    XSD_SUFFIXES,
    NOTEBOOK_SUFFIXES,
    OFD_SUFFIXES,
    OUTLINE_SUFFIXES,
    OFFICE_SUFFIXES,
    PDF_SUFFIXES,
    RICH_TEXT_SUFFIXES,
    SCREENPLAY_SUFFIXES,
    SUBTITLE_SUFFIXES,
    TABLE_SUFFIXES,
    WEB_ARCHIVE_SUFFIXES,
    XLIFF_SUFFIXES,
    XPS_SUFFIXES,
    IMPORT_KIND_CAPS,
    IMPORT_KIND_SUFFIXES,
    classify_import_urls,
    file_url_to_path,
    single_compressed_kind,
)

__all__ = [
    "CliDecision",
    "evaluate_cli_args",
    "sanitize_qt_args",
    "usage_text",
]

_HELP_FLAGS = frozenset({"-h", "--help"})
_VERSION_FLAGS = frozenset({"-V", "-v", "--version"})

# Qt 自有带值开关（QGuiApplication / QApplication 文档
# 口径，单横线形；双横线与 = 形同认）。消费下一参数。
_QT_VALUE_OPTIONS = frozenset(
    {
        "platform",
        "platformpluginpath",
        "platformtheme",
        "plugin",
        "qwindowgeometry",
        "qwindowicon",
        "qwindowtitle",
        "style",
        "stylesheet",
        "session",
        "display",
        "geometry",
        "font",
        "fn",
        "background",
        "bg",
        "foreground",
        "fg",
        "button",
        "btn",
        "name",
        "title",
        "visual",
        "ncols",
        "im",
        "inputstyle",
        "qmljsdebugger",
    }
)
# Qt 自有无值开关。
_QT_FLAG_OPTIONS = frozenset({"reverse", "cmap", "sync", "nograb", "dograb"})

_MAX_ECHO = 80

# -qwindowgeometry 窗口尺寸上限（ADR-764）：单边
# 32768 覆盖多屏拼接跨度（实测 32768x4096 正常、
# 1000000x10 抗 SIGTERM）；面积 16384x8192 约
# 1.34 亿像素（实测同尺寸与 15360x8640 正常，
# 16384x16384 退出拖慢、20000x20000 抗 SIGTERM、
# 50000x50000 以上 QPainter 失效洪泛）。
_MAX_WINDOW_DIMENSION = 32768
_MAX_WINDOW_AREA = 16384 * 8192

# Qt 认的几何形：WxH 或 WxH±X±Y（小写 x；= 形与
# 大写 X 实测 Qt 忽略，不判定）。
_GEOMETRY_RE = re.compile(r"([0-9]+)x([0-9]+)(?:[+-][0-9]+[+-][0-9]+)?")


@dataclass(frozen=True)
class CliDecision:
    """参数判定：exit_code 为 None 表示照常启动 GUI。

    open_files 是要打开的导入参数原文（文本/字体/
    快照文件或文件夹的路径或 file:// 地址，ADR-854/
    856/859）；调用方
    须把它们从 argv 剥掉再交给 QApplication，并传给
    bootstrap 逐个进导入预览。open_file 是其中第一
    个（无文件为 None），供单文件旧调用方。exit_code
    非 None 时两者恒空。
    """

    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    open_file: str | None = None
    open_files: tuple[str, ...] = ()


def usage_text(version: str) -> str:
    """用法文本（help 与错误共用，单一事实源）。"""
    return (
        f"typetype {version} — 中文跟打练习\n"
        "用法: typetype [选项] [文件、文件夹或压缩包...]\n"
        "  -h, --help       显示本用法并退出\n"
        "  -V, --version    显示版本并退出\n"
        "文件: 文本 .txt/.md/.markdown（至多 20 个）、字体 .ttf/.otf/.ttc\n"
        "  （至多 100 个）、快照 .json（至多 20 个），或装有这些文件的文件夹/\n"
        "  .zip/.tar/.tar.gz 等压缩包与 .jar/.apk/.whl/.nupkg/.vsix 等\n"
        "  同容器包（各至多 20 个）；单个文件也可\n"
        "  压缩一层（.txt.gz/.ttf.xz/.json.bz2/.txt.Z/.md.lzma，\n"
        "  内层后缀定类；.tar.Z/.taz/.tar.lzma 同认）；\n"
        "  电子书 .epub 按章节展开为文本（至多 20 本）、\n"
        "  办公文档 .docx/.docm/.dotx/.dotm/.odt/.ott/.pptx/.pptm/\n"
        "  .potx/.potm/.ppsx/.ppsm/.odp/.otp/.xlsx/.xlsm/.xltx/.xltm/\n"
        "  .ods/.ots/.odg/.otg/.fodt/.fodp/.fods/.fodg/.sxw/.stw/.sxg/\n"
        "  .sxc/.stc/.sxi/.sti/.sxd/.std 抽正文为文本\n"
        "  （至多 20 个）、\n"
        "  网页 .html/.htm/.xhtml 与 .rtf 抽正文为文本（至多 20 个）、\n"
        "  .pdf 抽文字层为文本（至多 20 个）、\n"
        "  字幕 .srt/.vtt/.ass/.ssa/.ttml/.dfxp/.sbv/.smi/.sami\n"
        "  抽台词为文本（至多 20 个）、\n"
        "  歌词 .lrc 抽歌词为文本（至多 20 个）、\n"
        "  表格 .csv/.tsv 抽单元格为文本（至多 20 个）、\n"
        "  邮件 .eml/.mbox 抽主题与正文为文本（至多 20 个）、\n"
        "  电子书 .fb2 抽书名与正文为文本（至多 20 本）、\n"
        "  网页存档 .mhtml/.mht/.webarchive 抽标题与正文为文本\n"
        "  （至多 20 个）、\n"
        "  笔记本 .ipynb 抽单元正文为文本（至多 20 个）、\n"
        "  大纲/思维导图 .xmind/.mm/.opml 抽节点文字为文本\n"
        "  （至多 20 个）、\n"
        "  翻译文件 .po/.pot 抽原文与译文为文本（至多 20 个）、\n"
        "  文献库 .bib/.ris/.nbib 抽题名与摘要为文本（至多 20 个）、\n"
        "  日历/名片 .ics/.ical/.vcf/.vcard 抽标题与说明为文本\n"
        "  （至多 20 个）、\n"
        "  标记文本 .tex/.org/.rst/.adoc/.asciidoc 抽正文为文本\n"
        "  （至多 20 个）、\n"
        "  剧本 .fountain/.fdx 抽场景与对白为文本（至多 20 个）、\n"
        "  MIDI .mid/.midi/.kar 抽歌词为文本（至多 20 个）、\n"
        "  OFD 版式文档 .ofd 抽正文为文本（至多 20 个）、\n"
        "  电子书 .mobi/.azw/.azw3/.prc 抽书名与正文为文本（至多 20 本）、\n"
        "  翻译文件 .xliff/.xlf/.sdlxliff/.tmx 抽原文与译文为文本\n"
        "  （至多 20 个）、\n"
        "  订阅源 .rss/.atom/.rdf 抽标题与正文为文本（至多 20 个）、\n"
        "  笔记导出 .enex 抽标题与正文为文本（至多 20 个）、\n"
        "  XPS 版式文档 .xps/.oxps 抽正文为文本（至多 20 个）、\n"
        "  Anki 卡组 .apkg/.colpkg 抽卡片文字为文本（至多 20 个）、\n"
        "  旧版办公文档 .doc/.dot/.xls/.xlt/.ppt/.pps 抽正文为文本\n"
        "  （至多 20 个）、\n"
        "  Outlook 邮件 .msg 抽主题与正文为文本（至多 20 个）、\n"
        "  Visio 绘图 .vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm\n"
        "  抽形状文字为文本（至多 20 个）、\n"
        "  图表 .drawio/.dio/.excalidraw/.svg/.svgz\n"
        "  抽标签文字为文本（至多 20 个）、\n"
        "  CAD 图纸 .dxf 抽标注文字为文本（至多 20 个）、\n"
        "  地理标注 .kml/.kmz/.gpx 抽地标与航点名称说明为文本\n"
        "  （至多 20 个）、\n"
        "  播放列表 .m3u/.m3u8/.pls/.cue/.xspf/.asx 抽曲目文字\n"
        "  为文本（至多 20 个）、\n"
        "  乐谱 .musicxml/.mxl/.mscz/.mscx 抽歌词与谱面文字\n"
        "  为文本（至多 20 个）、\n"
        "  本地化翻译 .resx/.strings/.arb/.ftl/.mo 抽文案\n"
        "  为文本（至多 20 个）、\n"
        "  PostScript .ps/.eps/.epsf 抽正文为文本\n"
        "  （至多 20 个）、\n"
        "  音频 .mp3/.flac/.ogg/.opus/.m4a/.wav/.wma 等\n"
        "  抽内嵌歌词为文本（至多 20 个）、\n"
        "  视频 .mp4/.mov/.mkv/.webm/.avi/.wmv/.flv 等\n"
        "  抽内嵌字幕为文本（至多 20 个）、\n"
        "  图片 .jpg/.png/.gif/.webp/.tif/.heic/.avif/.psd 等\n"
        "  抽内嵌说明文字为文本（至多 20 个）、\n"
        "  3D 模型 .obj/.stl/.gltf/.glb/.dae/.3mf/.step/.ifc 等\n"
        "  抽名称与说明为文本（至多 20 个）、\n"
        "  设计稿 .sketch/.xd/.bmml 抽界面文字为文本\n"
        "  （至多 20 个）、\n"
        "  白板 .canvas/.tldr 抽卡片文字为文本\n"
        "  （至多 20 个）、\n"
        "  数据库 .sqlite/.sqlite3/.db 抽文本单元格为文本\n"
        "  （至多 20 个）、\n"
        "  结构化数据 .xml/.jsonl/.ndjson/.yaml/.yml/.toml/.ini/.cfg\n"
        "  抽字符串值为文本（至多 20 个）、\n"
        "  平台条目 .plist/.properties/.desktop/.directory/.reg/.inf/.service\n"
        "  抽名称/说明/文案为文本（至多 20 个）、\n"
        "  系统安装包 .deb/.rpm 收包内文本/字体/快照成员\n"
        "  （至多 20 个）、\n"
        "  ISO 镜像 .iso 收镜像内文本/字体/快照成员\n"
        "  （至多 20 个）、\n"
        "  Cabinet 包 .cab 收包内文本/字体/快照成员\n"
        "  （至多 20 个）、\n"
        "  XAR 包 .pkg/.xar 收包内文本/字体/快照成员\n"
        "  （至多 20 个）、\n"
        "  7z 包 .7z 收包内文本/字体/快照成员\n"
        "  （至多 20 个）、\n"
        "  ar/cpio 归档 .ar/.a/.cpio（.cpio.gz/.bz2/.xz/.Z/.lzma 压缩形）\n"
        "  收归档内文本/字体/快照成员（至多 20 个）、\n"
        "  MDict 词典 .mdx 抽词条与释义为文本（至多 20 个）、\n"
        "  StarDict 词典 .ifo（同目录 .idx/.dict 三件套）\n"
        "  抽词条与释义为文本（至多 20 个）、\n"
        "  DSL 词典 .dsl/.dsl.dz 抽词条与释义为文本\n"
        "  （至多 20 个）、\n"
        "  dictd 词典 .index（同目录 .dict/.dict.dz 两件套）\n"
        "  抽词条与释义为文本（至多 20 个）、\n"
        "  XDXF 词典 .xdxf/.xdxf.dz 抽词条与释义为文本\n"
        "  （至多 20 个）、\n"
        "  TBX 术语库 .tbx 抽术语与释义为文本（至多 20 个）、\n"
        "  TEI 学术文本 .tei 抽题名与正文为文本（至多 20 个）、\n"
        "  DITA 技术文档 .dita/.ditamap 抽题名与正文为文本（至多 20 个）、\n"
        "  JATS 期刊论文 .nxml 抽题名与正文为文本（至多 20 个）、\n"
        "  DocBook 文档 .dbk 抽题名与正文为文本（至多 20 个）、\n"
        "  AbiWord 文档 .abw/.zabw 抽题名与正文为文本（至多 20 个）、\n"
        "  GraphML 图 .graphml 抽图题与节点/边标签为文本（至多 20 个）、\n"
        "  GEDCOM 家谱 .ged 抽人物/关系/备注为文本（至多 20 个）、\n"
        "  GeoJSON/TopoJSON 地理数据 .geojson/.topojson 抽地名与说明为文本"
        "（至多 20 个）、\n"
        "  OSM 地图数据 .osm 抽地名与说明为文本（至多 20 个）、\n"
        "  GML 地理标记 .gml 抽地名与说明为文本（至多 20 个）、\n"
        "  DBF 属性表 .dbf 抽名称与说明为文本（至多 20 个）、\n"
        "  TCX 运动记录 .tcx 抽活动/课程名称与备注为文本（至多 20 个）、\n"
        "  HWPX 文档 .hwpx 抽题名与正文为文本（至多 20 个）、\n"
        "  Scribus 文档 .sla/.scd 抽题名与正文为文本（至多 20 个）、\n"
        "  Krita 文档 .kra/.krz 抽题名与文字形状为文本（至多 20 个）、\n"
        "  KiCad 设计文件 .kicad_sch/.kicad_pcb/.kicad_sym/.kicad_mod "
        "抽题名与文字标签为文本（至多 20 个）、\n"
        "  FreeCAD 文档 .FCStd 抽标签与标注文字为文本（至多 20 个）、\n"
        "  GIMP 文档 .xcf 抽注释与文字图层为文本（至多 20 个）、\n"
        "  InDesign IDML 文档 .idml 抽题名与故事正文为文本（至多 20 个）、\n"
        "  Illustrator 文档 .ai/.ait 抽画板文字为文本（至多 20 个）、\n"
        "  MindManager 导图 .mmap/.mmat/.xmmap/.xmmat 抽主题与备注为文本"
        "（至多 20 个）、\n"
        "  SimpleMind 导图 .smmx 抽主题与备注为文本（至多 20 个）、\n"
        "  CmapTools 概念图 .cxl 抽命题与概念为文本（至多 20 个）、\n"
        "  GEXF 图 .gexf 抽节点与边标签为文本（至多 20 个）、\n"
        "  XGMML 图 .xgmml 抽节点与边标签为文本（至多 20 个）、\n"
        "  TGF 图 .tgf 抽节点与边标签为文本（至多 20 个）、\n"
        "  Graphviz 图 .gv 抽图题与节点/边标签为文本（至多 20 个）、\n"
        "  Pajek 图 .net 抽网络题与节点/边标签为文本（至多 20 个）、\n"
        "  SIF 图 .sif 抽节点与关系为文本（至多 20 个）、\n"
        "  LEDA 图 .gw/.lgr 抽节点与边标签为文本（至多 20 个）、\n"
        "  Tulip 图 .tlp 抽节点与边标签为文本（至多 20 个）、\n"
        "  GUESS 图 .gdf 抽节点与边标签为文本（至多 20 个）、\n"
        "  UCINET DL 图 .dl 抽标签与关系为文本（至多 20 个）、\n"
        "  PlantUML 图 .puml/.plantuml 抽参与者与消息为文本（至多 20 个）、\n"
        "  Mermaid 图 .mmd/.mermaid 抽节点与消息为文本（至多 20 个）、\n"
        "  D2 图 .d2 抽形状与连线为文本（至多 20 个）、\n"
        "  BPMN 图 .bpmn 抽流程与节点/连线为文本（至多 20 个）、\n"
        "  DMN 决策模型 .dmn 抽决策与规则为文本（至多 20 个）、\n"
        "  CMMN 案例模型 .cmmn 抽案例与准则为文本（至多 20 个）、\n"
        "  ArchiMate 架构模型 .archimate 抽元素与关系为文本（至多 20 个）、\n"
        "  UML XMI 模型 .xmi/.uml 抽元素与关系为文本（至多 20 个）、\n"
        "  EMF Ecore 元模型 .ecore 抽包/类/成员为文本（至多 20 个）、\n"
        "  OWL 本体 .owl 抽实体与关系为文本（至多 20 个）、\n"
        "  Turtle RDF .ttl 抽主体与关系为文本（至多 20 个）、\n"
        "  JSON-LD .jsonld 抽主体与关系为文本（至多 20 个）、\n"
        "  N-Triples/N-Quads .nt/.nq 抽主体与关系为文本（至多 20 个）、\n"
        "  TriG .trig 抽主体与关系为文本（至多 20 个）、\n"
        "  SPARQL .rq/.sparql 抽变量与三元组模式为文本（至多 20 个）、\n"
        "  GraphQL .graphql/.gql 抽类型与字段为文本（至多 20 个）、\n"
        "  Protobuf .proto 抽消息与字段为文本（至多 20 个）、\n"
        "  Thrift .thrift 抽结构体与字段为文本（至多 20 个）、\n"
        "  Cap'n Proto .capnp 抽结构体与字段为文本（至多 20 个）、\n"
        "  FlatBuffers .fbs 抽表与字段为文本（至多 20 个）、\n"
        "  Avro .avsc/.avpr 抽记录与字段为文本（至多 20 个）、\n"
        "  XML Schema .xsd 抽元素与类型为文本（至多 20 个）、\n"
        "  RELAX NG .rng 抽定义与元素为文本（至多 20 个）、\n"
        "  Schematron .sch 抽规则与断言为文本（至多 20 个）、\n"
        "  DTD .dtd 抽元素与属性为文本（至多 20 个）、\n"
        "  RELAX NG 紧凑语法 .rnc 抽定义与元素为文本（至多 20 个）、\n"
        "  YANG .yang 抽模块与叶为文本（至多 20 个）、\n"
        "  ASN.1 .asn/.asn1 抽模块与定义为文本（至多 20 个）、\n"
        "  WSDL .wsdl 抽消息与操作为文本（至多 20 个）、\n"
        "  XSLT .xsl/.xslt 抽模板与指令为文本（至多 20 个）、\n"
        "  XProc .xpl 抽步骤与端口为文本（至多 20 个）、\n"
        "  XQuery .xq/.xquery 抽声明与子句为文本（至多 20 个）、\n"
        "  SCXML .scxml 抽状态与转换为文本（至多 20 个）、\n"
        "  VoiceXML .vxml 抽对话与提示为文本（至多 20 个）、\n"
        "  SRGS 语法 .grxml 抽规则与择一为文本（至多 20 个）、\n"
        "  SSML 语音合成 .ssml 抽朗读文字与标注为文本（至多 20 个）、\n"
        "  EMMA 多模态标注 .emma 抽解释与标注为文本（至多 20 个）、\n"
        "  SMIL 多媒体演示 .smil 抽媒体与时序为文本（至多 20 个）、\n"
        "  MathML 数学公式 .mml 抽公式为文本（至多 20 个）、\n"
        "  InkML 数字墨迹 .inkml 抽标注与笔迹为文本（至多 20 个）、\n"
        "  Notation3 规则 .n3 抽规则与关系为文本（至多 20 个）、\n"
        "  RIF 规则 .rif 抽规则为文本（至多 20 个）、\n"
        "  OWL 本体 .ofn 抽声明与公理为文本（至多 20 个）、\n"
        "  OBO 本体 .obo 抽术语与关系为文本（至多 20 个）、\n"
        "  ShEx 形状 .shex 抽形状与三元组约束为文本（至多 20 个）、\n"
        "  Manchester 本体 .omn 抽帧与关系为文本（至多 20 个）、\n"
        "  OWL/XML 本体 .owx 抽声明与公理为文本（至多 20 个）、\n"
        "  CLIPS 规则 .clp 抽模板与规则为文本（至多 20 个）、\n"
        "  Drools 规则 .drl 抽类型与规则为文本（至多 20 个）、\n"
        "  Prolog 规则 .prolog 抽事实与规则为文本（至多 20 个）、\n"
        "  MiniZinc 约束模型 .mzn 抽声明与约束为文本（至多 20 个）、\n"
        "  ASP 回答集程序 .lp 抽事实与规则为文本（至多 20 个）、\n"
        "  SMT-LIB 约束问题 .smt2 抽声明与断言为文本（至多 20 个）、\n"
        "  TPTP 定理证明问题 .tptp 抽公式为文本（至多 20 个）、\n"
        "  TLA+ 规约 .tla 抽定义与定理为文本（至多 20 个）、\n"
        "  Alloy 规约 .als 抽签名与断言为文本（至多 20 个）、\n"
        "  Promela 规约 .pml 抽进程与性质为文本（至多 20 个）、\n"
        "  NuSMV 模型 .smv 抽模块与性质为文本（至多 20 个）、\n"
        "  PRISM 模型 .prism 抽模块与命令为文本（至多 20 个）、\n"
        "  mCRL2 规约 .mcrl2 抽进程与方程为文本（至多 20 个）、\n"
        "  CSP 规约 .csp 抽通道与定义为文本（至多 20 个）、\n"
        "  Lean 证明 .lean 抽定义与定理为文本（至多 20 个）、\n"
        "  Coq 证明 .v 抽定义与定理为文本（至多 20 个）、\n"
        "  Isabelle 证明 .thy 抽定义与定理为文本（至多 20 个）、\n"
        "  Agda 证明 .agda 抽定义与定理为文本（至多 20 个）、\n"
        "  Idris 程序 .idr 抽定义与定理为文本（至多 20 个）、\n"
        "  Dafny 程序 .dfy 抽定义与定理为文本（至多 20 个）、\n"
        "  F* 程序 .fst 抽定义与定理为文本（至多 20 个）、\n"
        "  ATS 程序 .dats 抽定义与定理为文本（至多 20 个）、\n"
        "  PVS 理论 .pvs 抽定义与定理为文本（至多 20 个）、\n"
        "  Boogie 程序 .bpl 抽定义与定理为文本（至多 20 个）、\n"
        "  Viper 程序 .vpr 抽定义与定理为文本（至多 20 个）、\n"
        "  Why3 程序 .mlw 抽定义与定理为文本（至多 20 个）、\n"
        "  Maude 规约 .maude 抽模块与方程为文本（至多 20 个）、\n"
        "  K 规约 .k 抽模块与规则为文本（至多 20 个）、\n"
        "  B 机器 .mch 抽子句与操作为文本（至多 20 个）、\n"
        "  VDM-SL 规约 .vdmsl 抽定义节为文本（至多 20 个）、\n"
        "  Lustre 程序 .lus 抽顶层单元为文本（至多 20 个）、\n"
        "  UPPAAL 模型 .xta 抽顶层单元为文本（至多 20 个）、\n"
        "  Petri 网 .pnml 抽网元素为文本（至多 20 个）、\n"
        "  Event-B .bum/.buc 抽模型元素为文本（至多 20 个）、\n"
        "  Tamarin .spthy 抽顶层单元为文本（至多 20 个）、\n"
        "  ProVerif .pv 抽顶层声明为文本（至多 20 个）、\n"
        "  EasyCrypt .ec 抽顶层命令为文本（至多 20 个）、\n"
        "  Scyther .spdl 抽协议角色为文本（至多 20 个）、\n"
        "  AVISPA .hlpsl 抽角色目标为文本（至多 20 个）、\n"
        "  Verifpal .vp 抽主体消息查询为文本（至多 20 个）、\n"
        "  Alice & Bob .anb 抽类型知识动作目标为文本（至多 20 个）、\n"
        "  CryptoVerif .cv 抽声明查询过程为文本（至多 20 个）、\n"
        "  P语言 .p 抽事件机器规格为文本（至多 20 个）、\n"
        "  DiVinE .dve 抽进程系统为文本（至多 20 个）、\n"
        "  TTCN-3 .ttcn3 抽模块定义为文本（至多 20 个）、\n"
        "  Esterel .strl 抽模块声明与主体为文本（至多 20 个）、\n"
        "  SDL .sdl 抽系统进程状态为文本（至多 20 个）、\n"
        "  MSC .msc 抽消息序列为文本（至多 20 个）、\n"
        "  VDM++ .vdmpp 抽类定义为文本（至多 20 个）、\n"
        "  LOTOS .lotos 抽规约行为为文本（至多 20 个）、\n"
        "  CafeOBJ .cafe 抽模块定义为文本（至多 20 个）、\n"
        "  CASL .casl 抽规约定义为文本（至多 20 个）、\n"
        "  RAISE .rsl 抽规约定义为文本（至多 20 个）、\n"
        "  AADL .aadl 抽架构定义为文本（至多 20 个）、\n"
        "  SysML .sysml 抽模型定义为文本（至多 20 个）、\n"
        "  ANTLR .g4 抽文法规则为文本（至多 20 个）、\n"
        "  ABNF .abnf 抽文法规则为文本（至多 20 个）、\n"
        "  EBNF .ebnf 抽文法规则为文本（至多 20 个）、\n"
        "  BNF .bnf 抽文法规则为文本（至多 20 个）、\n"
        "  PEG .peg 抽文法规则为文本（至多 20 个）、\n"
        "  Lark .lark 抽文法规则为文本（至多 20 个）、\n"
        "  Pest .pest 抽文法规则为文本（至多 20 个）、\n"
        "  Nearley .ne 抽文法规则为文本（至多 20 个）、\n"
        "  Peggy .pegjs/.peggy 抽文法规则为文本（至多 20 个）、\n"
        "  Ohm .ohm 抽文法规则为文本（至多 20 个）、\n"
        "  Langium .langium 抽文法规则为文本（至多 20 个）、\n"
        "  Xtext .xtext 抽文法规则为文本（至多 20 个）、\n"
        "  textX .tx 抽文法规则为文本（至多 20 个）、\n"
        "  JavaCC .jj 抽文法规则为文本（至多 20 个）、\n"
        "  CUP .cup 抽文法规则为文本（至多 20 个）、\n"
        "  JFlex .flex/.jflex 抽词法规则为文本（至多 20 个）、\n"
        "  Bison .y/.ypp 抽文法规则为文本（至多 20 个）、\n"
        "  Flex .l/.lex 抽词法规则为文本（至多 20 个）、\n"
        "  re2c .re 抽词法规则为文本（至多 20 个）、\n"
        "  Ragel .rl/.rh 抽状态机规则为文本（至多 20 个）、\n"
        "  gperf .gperf 抽关键词表为文本（至多 20 个）、\n"
        "  Menhir .mly 抽文法规则为文本（至多 20 个）、\n"
        "  ocamllex .mll 抽词法规则为文本（至多 20 个）、\n"
        "  Jison .jison 抽文法规则为文本（至多 20 个）、\n"
        "  Coco/R .atg 抽文法规则为文本（至多 20 个）、\n"
        "  SableCC .sablecc 抽文法规则为文本（至多 20 个）、\n"
        "  LALRPOP .lalrpop 抽文法规则为文本（至多 20 个）、\n"
        "  BNFC .cf 抽文法规则为文本（至多 20 个）、\n"
        "  SDF3 .sdf3 抽文法规则为文本（至多 20 个）、\n"
        "  Rascal .rsc 抽文法规则为文本（至多 20 个）、\n"
        "  Alex .x 抽词法规则为文本（至多 20 个）、\n"
        "  JJTree .jjt 抽文法规则为文本（至多 20 个）、\n"
        "  Lezer .grammar 抽文法规则为文本（至多 20 个）、\n"
        "  Lemon .lemon 抽文法规则为文本（至多 20 个）、\n"
        "  Pegen .gram 抽文法规则为文本（至多 20 个）、\n"
        "  Marpa .slif 抽文法规则为文本（至多 20 个）、\n"
        "  Pegex .pgx 抽文法规则为文本（至多 20 个）、\n"
        "  Treetop .treetop 抽文法规则为文本（至多 20 个）、\n"
        "  Citrus .citrus 抽文法规则为文本（至多 20 个）、\n"
        "  JSGF .jsgf 抽文法规则为文本（至多 20 个）、\n"
        "  FSG .fsg 抽文法规则为文本（至多 20 个）、\n"
        "  ARPA .arpa 抽语言模型为文本（至多 20 个）、\n"
        "  MLF .mlf 抽主标注文件为文本（至多 20 个）、\n"
        "  CTM .ctm 抽时间标记转写为文本（至多 20 个）、\n"
        "  STM .stm 抽分段转写为文本（至多 20 个）、\n"
        "  RTTM .rttm 抽说话人分段为文本（至多 20 个）、\n"
        "  UEM .uem 抽评分区间为文本（至多 20 个）、\n"
        "  TRN .trn 抽转写为文本（至多 20 个）、\n"
        "  TextGrid .textgrid 抽标注为文本（至多 20 个）、\n"
        "  EAF .eaf 抽标注为文本（至多 20 个）、\n"
        "  EXB .exb 抽标注为文本（至多 20 个）、\n"
        "  CHA .cha 抽转写为文本（至多 20 个）、\n"
        "  TRS .trs 抽转写为文本（至多 20 个）、\n"
        "  ANVIL .anvil 抽标注为文本（至多 20 个）、\n"
        "  HTK 标签 .lab 抽标签为文本（至多 20 个）、\n"
        "  TIMIT 对齐 .phn/.wrd 抽对齐为文本（至多 20 个）、\n"
        "  FLExText .flextext 抽隔行对照为文本（至多 20 个）、\n"
        "  LIFT .lift 抽词典为文本（至多 20 个）、\n"
        "  SFM .sfm 抽标记记录为文本（至多 20 个）、\n"
        "  CoNLL-U .conllu 抽标注句为文本（至多 20 个）、\n"
        "  brat .ann 抽标注为文本（至多 20 个）、\n"
        "  NAF .naf 抽标注为文本（至多 20 个）、\n"
        "  FoLiA .folia 抽标注为文本（至多 20 个）、\n"
        "  GATE .gate 抽标注为文本（至多 20 个）、\n"
        "  TCF .tcf 抽标注为文本（至多 20 个）、\n"
        "  CoNLL .conll 抽标注为文本（至多 20 个）、\n"
        "  MRG .mrg 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-X .conllx 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-2009 .conll09 抽标注为文本（至多 20 个）、\n"
        "  IOB .iob/.iob2 抽标注为文本（至多 20 个）、\n"
        "  BIOES/BILOU .bioes/.bilou 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-U Plus .conllup 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-2003 .conll03 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-2012 .conll12 抽标注为文本（至多 20 个）、\n"
        "  PENMAN .penman 抽标注为文本（至多 20 个）、\n"
        "  SDP .sdp 抽标注为文本（至多 20 个）、\n"
        "  BIO .bio 抽标注为文本（至多 20 个）、\n"
        "  BMES .bmes 抽标注为文本（至多 20 个）、\n"
        "  CoNLL-2002 .conll02 抽标注为文本（至多 20 个）、\n"
        "  M2 .m2 抽标注为文本（至多 20 个）、\n"
        "  A1/A2 .a1/.a2 抽标注为文本（至多 20 个）、\n"
        "  PubTator .pubtator 抽标注为文本（至多 20 个）、\n"
        "  FASTA .fasta 抽序列为文本（至多 20 个）、\n"
        "  FASTQ .fastq 抽测序为文本（至多 20 个）、\n"
        "  SAM .sam 抽比对为文本（至多 20 个）、\n"
        "  GFF3 .gff3 抽标注为文本（至多 20 个）、\n"
        "  BED .bed 抽区间为文本（至多 20 个）、\n"
        "  GTF .gtf 抽注释为文本（至多 20 个）、\n"
        "  GenBank .gb/.gbk 抽序列为文本（至多 20 个）、\n"
        "  EMBL .embl 抽序列为文本（至多 20 个）、\n"
        "  GFA .gfa 抽组装图为文本（至多 20 个）、\n"
        "  PDB .pdb 抽结构为文本（至多 20 个）、\n"
        "  XYZ .xyz 抽坐标为文本（至多 20 个）、\n"
        "  MOL/SDF .mol/.sdf 抽结构为文本（至多 20 个）、\n"
        "  MOL2 .mol2 抽结构为文本（至多 20 个）、\n"
        "  CIF .cif 抽结构为文本（至多 20 个）、\n"
        "  GRO .gro 抽结构为文本（至多 20 个）、\n"
        "  PSF .psf 抽拓扑为文本（至多 20 个）、\n"
        "  PRMTOP .prmtop/.parm7 抽拓扑为文本（至多 20 个）、\n"
        "  TOP .top/.itp 抽拓扑为文本（至多 20 个）、\n"
        "  INPCRD .inpcrd/.rst7 抽坐标为文本（至多 20 个）、\n"
        "  LAMMPS .lammpstrj/.dump 抽轨迹为文本（至多 20 个）、\n"
        "  POSCAR .poscar/.contcar 抽结构为文本（至多 20 个）、\n"
        "  XSF .xsf 抽结构为文本（至多 20 个）、\n"
        "  CELL .cell 抽结构为文本（至多 20 个）、\n"
        "  PARAM .param 抽参数为文本（至多 20 个）、\n"
        "  FDF .fdf 抽输入为文本（至多 20 个）\n"
        "  （路径或 file 地址），启动后按拖放同路分组导入；也可给\n"
        "  仓库订阅链接（GitHub/Gitee/GitLab 仓库或 ott-repo.json\n"
        "  地址，至多 20 个），启动后逐个打开添加订阅并预览，\n"
        "  不自动订阅。\n"
        "Qt 平台/样式等开关（如 -platform offscreen）原样透传。\n"
    )


def _echo(arg: str) -> str:
    """错误回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in arg if ch.isprintable())
    if len(cleaned) > _MAX_ECHO:
        cleaned = cleaned[:_MAX_ECHO] + "…"
    return cleaned or "(不可打印参数)"


def _error(version: str, message: str) -> CliDecision:
    return CliDecision(exit_code=2, stderr=f"错误: {message}\n" + usage_text(version))


# 直给文件按类封顶（ADR-859，口径单点 import_expand）：
# 文本每个都要逐个预览确认（ADR-856 上限 20）、字体
# 单次入库 100（ADR-844）、快照单文档预览 1（ADR-845）。
# 文件夹展开的封顶在分类单点静默截断（同拖放），直给
# 超封顶则明说退出——逐个点名的文件丢哪个都不该静默。
# 直给文件夹上限：展开内容另有分类封顶与扫盘预算，
# 文件夹本身给多了多半是通配误伤，明说退出。
MAX_OPEN_FOLDERS = 20
# 直给压缩包上限（ADR-865/866）：与文件夹同口径。
MAX_OPEN_ARCHIVES = 20
_KIND_LABELS = {
    "text": "文本文件",
    "font": "字体文件",
    "snapshot": "快照文件",
    "repo": "仓库订阅链接",
}
# 仓库订阅链接一次至多 20 个（ADR-864）：添加订阅
# 对话框逐个预填预览确认（与文本队列同封顶）；直给
# 超封顶明说退出，不静默丢弃点名给的链接。
MAX_OPEN_REPOS = 20


def _open_arg_kind(
    arg: str,
    classify_repo_url: Callable[[str], str] | None = None,
) -> tuple[str, str | None]:
    """导入参数校验（ADR-859）：(kind, problem)。

    kind 是 text/font/snapshot/folder，problem 非 None
    时 kind 为空。只 stat 不打开文件内容：FIFO/设备
    文件在导入读取时会阻塞或无尽读，预检就明说拒绝。
    文件夹预扫一遍分类单点：里面没有可认文件（或全
    在深度/预算外）明说退出，不开一个什么都不发生
    的窗口。file:// 地址先还原本地路径（口径单点
    import_expand.file_url_to_path）。
    """
    if arg == "-":
        return (
            "",
            "不支持从标准输入打开，请给文本/字体/快照文件、文件夹、压缩包或仓库订阅链接",
        )
    # 仓库订阅链接（ADR-863）：判定口径单点在 ott_sdk
    # classify_repo_subscription_url，utils 层不得导入
    # ott_sdk（分层门禁），由入口 main 注入分类器；未注入
    # 时链接照旧明说不支持。file: 形不走仓库判定——本地
    # ott-repo.json 文件仍按快照 .json 导入（与拖放同口径，
    # 文件优先于订阅意图，同 ADR-853 剪贴板）。
    if classify_repo_url is not None and not arg.lower().startswith("file:"):
        try:
            normalized = classify_repo_url(arg)
        except Exception:  # noqa: BLE001 - 分类器异常不冒充认下链接
            normalized = ""
        if normalized:
            return "repo", None
    if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*://", arg) and not arg.lower().startswith(
        "file://"
    ):
        return "", (
            f"不支持的地址: {_echo(arg)}（只支持本地文件/文件夹/压缩包路径、file 地址或仓库订阅链接）"
        )
    path = file_url_to_path(arg) if arg.lower().startswith("file:") else arg
    if not path:
        return "", f"不支持的地址: {_echo(arg)}（只支持本地路径或 file 地址）"
    try:
        mode = os.stat(path).st_mode
    except OSError:
        return "", f"文件不存在: {_echo(arg)}"
    if stat.S_ISDIR(mode):
        folder = Path(path)
        if not folder.is_absolute():
            folder = folder.resolve()
        if not classify_import_urls([folder.as_uri()]):
            return "", (
                f"文件夹里没有可导入的文件: {_echo(arg)}"
                "（认 .txt/.md/.markdown 文本、.ttf/.otf/.ttc 字体、.json 快照）"
            )
        return "folder", None
    if not stat.S_ISREG(mode):
        return "", f"不是普通文件: {_echo(arg)}"
    lowered = path.lower()
    if lowered.endswith(ARCHIVE_SUFFIXES):
        # ADR-865：压缩包与文件夹同口径预扫分类单点，
        # 空包/坏包明说退出，不开无事发生的窗口。
        archive = Path(path)
        if not archive.is_absolute():
            archive = archive.resolve()
        if not classify_import_urls([archive.as_uri()]):
            return "", (
                f"压缩包里没有可导入的文件: {_echo(arg)}"
                "（认 .txt/.md/.markdown 文本、.ttf/.otf/.ttc 字体、.json 快照）"
            )
        return "archive", None
    if lowered.endswith(EPUB_SUFFIXES):
        # ADR-870：电子书与压缩包同口径预扫分类单点，
        # 坏书/无正文章节明说退出，不开无事发生的窗口。
        book = Path(path)
        if not book.is_absolute():
            book = book.resolve()
        if not classify_import_urls([book.as_uri()]):
            return "", (
                f"电子书里没有可导入的文本: {_echo(arg)}"
                "（.epub 按章节展开，加密或损坏的书读不出正文）"
            )
        return "epub", None
    if lowered.endswith(OFFICE_SUFFIXES):
        # ADR-871：办公文档与电子书同口径预扫分类
        # 单点，坏文档/无正文明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"办公文档里没有可导入的文本: {_echo(arg)}"
                "（.docx/.docm/.dotx/.dotm/.odt/.ott/.pptx/.pptm/.potx/.potm/.ppsx/.ppsm/.odp/.otp/.xlsx/.xlsm/.xltx/.xltm/.ods/.ots/.odg/.otg/.fodt/.fodp/.fods/.fodg/.sxw/.stw/.sxg/.sxc/.stc/.sxi/.sti/.sxd/.std 抽正文，加密或损坏的文档读不出正文）"
            )
        return "office", None
    if lowered.endswith(RICH_TEXT_SUFFIXES):
        # ADR-872：网页/RTF 与办公文档同口径预扫分类
        # 单点，坏文件/无正文明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"富文本文件里没有可导入的文本: {_echo(arg)}"
                "（.html/.htm/.xhtml 网页与 .rtf 抽正文，损坏或只有脚本/样式的文件读不出正文）"
            )
        return "richtext", None
    if lowered.endswith(PDF_SUFFIXES):
        # ADR-873：PDF 与富文本同口径预扫分类单
        # 点，加密/扫描型/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PDF 里没有可导入的文本: {_echo(arg)}"
                "（.pdf 抽文字层，加密、扫描图片型或损坏的 PDF 读不出正文）"
            )
        return "pdf", None
    if lowered.endswith(SUBTITLE_SUFFIXES):
        # ADR-874：字幕与 PDF 同口径预扫分类单
        # 点，无台词/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"字幕文件里没有可导入的文本: {_echo(arg)}"
                "（.srt/.vtt/.ass/.ssa/.ttml/.dfxp/.sbv/.smi/.sami 抽台词，"
                "损坏或只有时间轴/样式的字幕读不出正文）"
            )
        return "subtitle", None
    if lowered.endswith(LYRICS_SUFFIXES):
        # ADR-876：歌词与字幕同口径预扫分类单
        # 点，无歌词/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"歌词文件里没有可导入的文本: {_echo(arg)}"
                "（.lrc 抽歌词，损坏或只有时间戳/元数据标签的歌词读不出正文）"
            )
        return "lyrics", None
    if lowered.endswith(TABLE_SUFFIXES):
        # ADR-876：表格与歌词同口径预扫分类单
        # 点，全空/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"表格文件里没有可导入的文本: {_echo(arg)}"
                "（.csv/.tsv 抽单元格，损坏或全空的表格读不出正文）"
            )
        return "table", None
    if lowered.endswith(MAIL_SUFFIXES):
        # ADR-877：邮件与表格同口径预扫分类单
        # 点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"邮件文件里没有可导入的文本: {_echo(arg)}"
                "（.eml/.mbox 抽主题与正文，损坏或只有附件/邮件头的邮件读不出正文）"
            )
        return "mail", None
    if lowered.endswith(FB2_SUFFIXES):
        # ADR-878：FictionBook 与邮件同口径预
        # 扫分类单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FictionBook 电子书里没有可导入的文本: {_echo(arg)}"
                "（.fb2 抽书名与正文，损坏或只有元数据/图片的电子书读不出正文）"
            )
        return "fb2", None
    if lowered.endswith(WEB_ARCHIVE_SUFFIXES):
        # ADR-879：网页存档与 FictionBook 同口
        # 径预扫分类单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"网页存档里没有可导入的文本: {_echo(arg)}"
                "（.mhtml/.mht/.webarchive 抽标题与正文，损坏或只有图片/样式的存档读不出正文）"
            )
        return "webarchive", None
    if lowered.endswith(NOTEBOOK_SUFFIXES):
        # ADR-880：笔记本与网页存档同口径预扫
        # 分类单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"笔记本里没有可导入的文本: {_echo(arg)}"
                "（.ipynb 抽单元正文，损坏或只有图片输出的笔记本读不出正文）"
            )
        return "notebook", None
    if lowered.endswith(OUTLINE_SUFFIXES):
        # ADR-882：大纲/思维导图与笔记本同口
        # 径预扫分类单点，无节点文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"大纲/思维导图里没有可导入的文本: {_echo(arg)}"
                "（.xmind/.mm/.opml 抽节点标题与备注，损坏或只有图片/样式的导图读不出文字）"
            )
        return "outline", None
    if lowered.endswith(GETTEXT_SUFFIXES):
        # ADR-883：gettext 翻译文件与大纲同
        # 口径预扫分类单点，无句子/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"翻译文件里没有可导入的文本: {_echo(arg)}"
                "（.po/.pot 抽原文与译文，损坏或只有文件头/注释的翻译文件读不出文字）"
            )
        return "gettext", None
    if lowered.endswith(BIBLIOGRAPHY_SUFFIXES):
        # ADR-884：文献库与翻译文件同口径
        # 预扫分类单点，无条目文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"文献库里没有可导入的文本: {_echo(arg)}"
                "（.bib/.ris/.nbib 抽题名/作者/出处/摘要，损坏或只有条目键/链接的文献库读不出文字）"
            )
        return "bibliography", None
    if lowered.endswith(CALENDAR_CARD_SUFFIXES):
        # ADR-885：日历/名片与文献库同口径
        # 预扫分类单点，无条目文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"日历/名片里没有可导入的文本: {_echo(arg)}"
                "（.ics/.ical/.vcf/.vcard 抽标题/地点/说明/姓名/机构，损坏或只有时间/邮箱/电话的日历名片读不出文字）"
            )
        return "calendarcard", None
    if lowered.endswith(MARKUP_SUFFIXES):
        # ADR-886：标记文本与日历名片同口径
        # 预扫分类单点，无正文/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"标记文本里没有可导入的文本: {_echo(arg)}"
                "（.tex/.org/.rst/.adoc/.asciidoc 抽标题/段落/列表，损坏或只有注释/代码/指令的标记文本读不出文字）"
            )
        return "markup", None
    if lowered.endswith(SCREENPLAY_SUFFIXES):
        # ADR-887：剧本与标记文本同口径预扫
        # 分类单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"剧本里没有可导入的文本: {_echo(arg)}"
                "（.fountain/.fdx 抽场景/动作/对白，损坏或只有标题页/注释的剧本读不出文字）"
            )
        return "screenplay", None
    if lowered.endswith(MIDI_SUFFIXES):
        # ADR-895：MIDI 与剧本同口径预扫分
        # 类单点，无歌词/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MIDI 文件里没有可导入的文本: {_echo(arg)}"
                "（.mid/.midi/.kar 抽歌词，损坏或只有乐器轨/没有歌词事件的 MIDI 读不出文字）"
            )
        return "midi", None
    if lowered.endswith(OFD_SUFFIXES):
        # ADR-896：OFD 与 MIDI 同口径预扫分类
        # 单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OFD 文档里没有可导入的文本: {_echo(arg)}"
                "（.ofd 抽标题与逐页正文，损坏、加密或只有图片/模板的 OFD 读不出文字）"
            )
        return "ofd", None
    if lowered.endswith(MOBI_SUFFIXES):
        # ADR-897：MOBI 与 OFD 同口径预扫分类
        # 单点，无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"电子书里没有可导入的文本: {_echo(arg)}"
                "（.mobi/.azw/.azw3/.prc 抽书名与正文，损坏、带 DRM 加密"
                "或只有图片的电子书读不出文字）"
            )
        return "mobi", None
    if lowered.endswith(XLIFF_SUFFIXES):
        # ADR-900：XLIFF/TMX 与 MOBI 同口径预
        # 扫分类单点，无句子/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"翻译文件里没有可导入的文本: {_echo(arg)}"
                "（.xliff/.xlf/.sdlxliff/.tmx 抽原文与译文，损坏或只有"
                "文件头/注释的翻译文件读不出文字）"
            )
        return "xliff", None
    if lowered.endswith(FEED_SUFFIXES):
        # ADR-902：订阅源与 XLIFF/TMX 同口径
        # 预扫分类单点，无条目文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"订阅源文件里没有可导入的文本: {_echo(arg)}"
                "（.rss/.atom/.rdf 抽标题与正文，损坏或只有"
                "频道信息/链接的订阅源读不出文字）"
            )
        return "feed", None
    if lowered.endswith(ENEX_SUFFIXES):
        # ADR-903：笔记导出与订阅源同口径预
        # 扫分类单点，无标题正文/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"笔记导出文件里没有可导入的文本: {_echo(arg)}"
                "（.enex 抽笔记标题与正文，损坏或只有"
                "附件/元数据的导出读不出文字）"
            )
        return "enex", None
    if lowered.endswith(XPS_SUFFIXES):
        # ADR-904：XPS 版式文档与笔记导出同
        # 口径预扫分类单点，无正文/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XPS 文档里没有可导入的文本: {_echo(arg)}"
                "（.xps/.oxps 抽逐页正文，损坏或只有"
                "图片/标题的文档读不出文字）"
            )
        return "xps", None
    if lowered.endswith(ANKI_SUFFIXES):
        # ADR-905：Anki 卡组与 XPS 版式文档
        # 同口径预扫分类单点，无卡片文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Anki 卡组里没有可导入的文本: {_echo(arg)}"
                "（.apkg/.colpkg 抽卡片字段文字，损坏或只有"
                "图片/音频的卡组读不出文字）"
            )
        return "anki", None
    if lowered.endswith(LEGACY_OFFICE_SUFFIXES):
        # ADR-906：旧版 Office 与 Anki 卡组同
        # 口径预扫分类单点，无正文/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"旧版办公文档里没有可导入的文本: {_echo(arg)}"
                "（.doc/.dot 抽正文、.xls/.xlt 抽单元格、"
                ".ppt/.pps 抽幻灯片文字，损坏、加密或只有"
                "图片的文档读不出文字）"
            )
        return "legacyoffice", None
    if lowered.endswith(MSG_SUFFIXES):
        # ADR-907：Outlook 邮件与旧版 Office
        # 同口径预扫分类单点，无正文/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Outlook 邮件里没有可导入的文本: {_echo(arg)}"
                "（.msg 抽主题与正文，损坏、加密或只有"
                "附件/主题的邮件读不出文字）"
            )
        return "msg", None
    if lowered.endswith(VISIO_SUFFIXES):
        # ADR-911：Visio 绘图与 Outlook 邮件
        # 同口径预扫分类单点，无形状文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Visio 绘图里没有可导入的文本: {_echo(arg)}"
                "（.vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm 抽形状文字，"
                "损坏、加密或只有图形的绘图读不出文字）"
            )
        return "visio", None
    if lowered.endswith(DIAGRAM_SUFFIXES):
        # ADR-912：图表与 Visio 绘图同口径
        # 预扫分类单点，无标签文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"图表里没有可导入的文本: {_echo(arg)}"
                "（.drawio/.dio/.excalidraw/.svg/.svgz 抽标签文字，"
                "损坏或只有图形的图表读不出文字）"
            )
        return "diagram", None
    if lowered.endswith(DXF_SUFFIXES):
        # ADR-913：CAD 图纸与图表同口径预扫
        # 分类单点，无标注文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CAD 图纸里没有可导入的文本: {_echo(arg)}"
                "（.dxf 抽标注文字，二进制 DXF、损坏或"
                "只有图形的图纸读不出文字）"
            )
        return "dxf", None
    if lowered.endswith(GEO_SUFFIXES):
        # ADR-914：地理标注与 CAD 图纸同口径
        # 预扫分类单点，无名称说明/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"地理标注里没有可导入的文本: {_echo(arg)}"
                "（.kml/.kmz/.gpx 抽地标与航点名称说明，"
                "损坏或只有坐标的标注读不出文字）"
            )
        return "geo", None
    if lowered.endswith(PLAYLIST_SUFFIXES):
        # ADR-915：播放列表与地理标注同口径
        # 预扫分类单点，无曲目文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"播放列表里没有可导入的文本: {_echo(arg)}"
                "（.m3u/.m3u8/.pls/.cue/.xspf/.asx 抽曲目文字，"
                "损坏或只有路径链接的清单读不出文字）"
            )
        return "playlist", None
    if lowered.endswith(SCORE_SUFFIXES):
        # ADR-916：乐谱与播放列表同口径预扫
        # 分类单点，无歌词文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"乐谱里没有可导入的文本: {_echo(arg)}"
                "（.musicxml/.mxl/.mscz/.mscx 抽歌词与谱面文字，"
                "损坏或只有音符没有文字的乐谱读不出文字）"
            )
        return "score", None
    if lowered.endswith(LOCALIZATION_SUFFIXES):
        # ADR-917：本地化翻译与乐谱同口径预
        # 扫分类单点，无文案/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"本地化翻译里没有可导入的文本: {_echo(arg)}"
                "（.resx/.strings/.arb/.ftl/.mo 抽文案，"
                "损坏或只有键名元数据的翻译文件读不出文字）"
            )
        return "localization", None
    if lowered.endswith(POSTSCRIPT_SUFFIXES):
        # ADR-918：PostScript 与本地化翻译
        # 同口径预扫分类单点，无正文/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PostScript 里没有可导入的文本: {_echo(arg)}"
                "（.ps/.eps/.epsf 抽正文，损坏、只有图形"
                "或文字已转曲线的文档读不出文字）"
            )
        return "postscript", None
    if lowered.endswith(AUDIO_SUFFIXES):
        # ADR-919：音频与 PostScript 同口
        # 径预扫分类单点，无歌词/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"音频里没有可导入的文本: {_echo(arg)}"
                "（抽内嵌歌词/章节/简介，损坏或标签里"
                "只有歌名歌手没有歌词的音频读不出文字）"
            )
        return "audio", None
    if lowered.endswith(VIDEO_SUFFIXES):
        # ADR-920：视频与音频同口径预扫分
        # 类单点，无字幕/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"视频里没有可导入的文本: {_echo(arg)}"
                "（抽内嵌文本字幕/章节/简介，损坏、只有位图字幕"
                "或只有片名没有字幕的视频读不出文字）"
            )
        return "video", None
    if lowered.endswith(IMAGE_SUFFIXES):
        # ADR-921：图片与视频同口径预扫分
        # 类单点，无说明文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"图片里没有可导入的文本: {_echo(arg)}"
                "（抽内嵌标题/说明/注释/关键词，损坏、只有标题"
                "或没有文字元数据的图片读不出文字）"
            )
        return "image", None
    if lowered.endswith(MODEL_SUFFIXES):
        # ADR-922：3D 模型与图片同口径预
        # 扫分类单点，无名称说明/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"3D 模型里没有可导入的文本: {_echo(arg)}"
                "（抽对象/节点/材质名称、说明与注释，损坏、只有标题"
                "或只有几何数据的模型读不出文字）"
            )
        return "model", None
    if lowered.endswith(DESIGN_SUFFIXES):
        # ADR-923：设计稿与 3D 模型同口径
        # 预扫分类单点，无界面文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"设计稿里没有可导入的文本: {_echo(arg)}"
                "（抽页面/画板名与界面文字，损坏、只有页面名"
                "或文字已转曲线的设计稿读不出文字）"
            )
        return "design", None
    if lowered.endswith(BOARD_SUFFIXES):
        # ADR-924：白板与设计稿同口径预扫
        # 分类单点，无文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"白板里没有可导入的文本: {_echo(arg)}"
                "（抽分组/页面/画框名与卡片文字，损坏、只有分组名"
                "或只有图片/链接节点的白板读不出文字）"
            )
        return "board", None
    if lowered.endswith(DATABASE_SUFFIXES):
        # ADR-925：数据库与白板同口径预扫
        # 分类单点，无文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"数据库里没有可导入的文本: {_echo(arg)}"
                "（抽表名与文本单元格，损坏、只有表名"
                "或只有数值/二进制数据的数据库读不出文字）"
            )
        return "database", None
    if lowered.endswith(STRUCTURED_SUFFIXES):
        # ADR-926：结构化数据与数据库同口
        # 径预扫分类单点，无文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"结构化数据里没有可导入的文本: {_echo(arg)}"
                "（抽字符串值，损坏、只有键名"
                "或只有数值/敏感字段的数据读不出文字）"
            )
        return "structured", None
    if lowered.endswith(PLATFORM_SUFFIXES):
        # ADR-927：平台条目与结构化数据同
        # 口径预扫分类单点，无文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"平台条目里没有可导入的文本: {_echo(arg)}"
                "（抽名称/说明/文案字符串，损坏、只有键名"
                "或只有数值/敏感字段的条目读不出文字）"
            )
        return "platform", None
    if lowered.endswith(MDICT_SUFFIXES):
        # ADR-936：MDict 词典与平台条目同口
        # 径预扫分类单点，无文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MDict 词典里没有可导入的文本: {_echo(arg)}"
                "（抽词条与释义，损坏、加密、LZO 压缩"
                "或只有词条没有释义的词典读不出文字）"
            )
        return "mdict", None
    if lowered.endswith(STARDICT_SUFFIXES):
        # ADR-937：StarDict 词典与 MDict
        # 同口径预扫分类单点，无文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"StarDict 词典里没有可导入的文本: {_echo(arg)}"
                "（抽词条与释义，须同目录有同主干的 .idx 与"
                " .dict/.dict.dz，损坏、缺件或只有词条没有"
                "释义的词典读不出文字）"
            )
        return "stardict", None
    if lowered.endswith(DSL_SUFFIXES):
        # ADR-938：DSL 词典与 StarDict 同口
        # 径预扫分类单点，无文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DSL 词典里没有可导入的文本: {_echo(arg)}"
                "（抽词条与释义，损坏或只有词条没有"
                "释义的词典读不出文字）"
            )
        return "dsl", None
    if lowered.endswith(DICTD_SUFFIXES):
        # ADR-939：dictd 词典与 DSL 同口径
        # 预扫分类单点，无文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"dictd 词典里没有可导入的文本: {_echo(arg)}"
                "（抽词条与释义，须同目录有同主干的"
                " .dict/.dict.dz，损坏、缺件或只有词条没有"
                "释义的词典读不出文字）"
            )
        return "dictd", None
    if lowered.endswith(XDXF_SUFFIXES):
        # ADR-940：XDXF 词典与 dictd 同口
        # 径预扫分类单点，无文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XDXF 词典里没有可导入的文本: {_echo(arg)}"
                "（抽词条与释义，损坏或只有词条没有"
                "释义的词典读不出文字）"
            )
        return "xdxf", None
    if lowered.endswith(TBX_SUFFIXES):
        # ADR-941：TBX 术语库与 XDXF 同
        # 口径预扫分类单点，无文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TBX 术语库里没有可导入的文本: {_echo(arg)}"
                "（抽术语与释义，损坏或只有单个术语"
                "没有释义与对应语的术语库读不出文字）"
            )
        return "tbx", None
    if lowered.endswith(TEI_SUFFIXES):
        # ADR-942：TEI 学术文本与 TBX
        # 同口径预扫分类单点，无文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TEI 学术文本里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文本读不出文字）"
            )
        return "tei", None
    if lowered.endswith(DITA_SUFFIXES):
        # ADR-943：DITA 技术文档与 TEI
        # 同口径预扫分类单点，无文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DITA 技术文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文档读不出文字）"
            )
        return "dita", None
    if lowered.endswith(JATS_SUFFIXES):
        # ADR-944：JATS 期刊论文与
        # DITA 同口径预扫分类单点，无
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JATS 期刊论文里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的论文读不出文字）"
            )
        return "jats", None
    if lowered.endswith(DOCBOOK_SUFFIXES):
        # ADR-945：DocBook 文档与 JATS
        # 同口径预扫分类单点，无文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DocBook 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文档读不出文字）"
            )
        return "docbook", None
    if lowered.endswith(ABIWORD_SUFFIXES):
        # ADR-946：AbiWord 文档与
        # DocBook 同口径预扫分类单点，
        # 无文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"AbiWord 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文档读不出文字）"
            )
        return "abiword", None
    if lowered.endswith(GRAPHML_SUFFIXES):
        # ADR-947：GraphML 图与 AbiWord
        # 同口径预扫分类单点，无标签/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GraphML 图里没有可导入的文本: {_echo(arg)}"
                "（抽图题与节点/边标签，损坏或只有图题"
                "没有标签的图读不出文字）"
            )
        return "graphml", None
    if lowered.endswith(GEDCOM_SUFFIXES):
        # ADR-948：GEDCOM 家谱与
        # GraphML 同口径预扫分类单点，
        # 无人物/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GEDCOM 家谱里没有可导入的文本: {_echo(arg)}"
                "（抽人物/关系/备注，损坏或只有题名"
                "没有人物的家谱读不出文字）"
            )
        return "gedcom", None
    if lowered.endswith(GEOJSON_SUFFIXES):
        # ADR-949：GeoJSON 地理数据与
        # GEDCOM 同口径预扫分类单点，
        # 无名称说明/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GeoJSON 地理数据里没有可导入的文本: {_echo(arg)}"
                "（抽地名与说明，损坏或只有坐标"
                "没有名称说明的地理数据读不出文字）"
            )
        return "geojson", None
    if lowered.endswith(OSM_SUFFIXES):
        # ADR-950：OSM 地图数据与
        # GeoJSON 同口径预扫分类单点，
        # 无名称说明/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OSM 地图数据里没有可导入的文本: {_echo(arg)}"
                "（抽地名与说明，损坏或只有坐标分类"
                "没有名称说明的地图数据读不出文字）"
            )
        return "osm", None
    if lowered.endswith(GML_SUFFIXES):
        # ADR-951：GML 地理标记与 OSM
        # 同口径预扫分类单点，无名称说
        # 明/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GML 地理标记里没有可导入的文本: {_echo(arg)}"
                "（抽地名与说明，损坏或只有几何"
                "没有名称说明的地理标记读不出文字）"
            )
        return "gml", None
    if lowered.endswith(DBF_SUFFIXES):
        # ADR-952：DBF 属性表与 GML 同
        # 口径预扫分类单点，无名称说
        # 明/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DBF 属性表里没有可导入的文本: {_echo(arg)}"
                "（抽名称与说明，损坏或只有数值分类"
                "没有名称说明的属性表读不出文字）"
            )
        return "dbf", None
    if lowered.endswith(TCX_SUFFIXES):
        # ADR-953：TCX 运动记录与 DBF
        # 同口径预扫分类单点，无名称备
        # 注/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TCX 运动记录里没有可导入的文本: {_echo(arg)}"
                "（抽活动/课程名称与备注，损坏或只有轨迹数值"
                "没有名称备注的运动记录读不出文字）"
            )
        return "tcx", None
    if lowered.endswith(HWPX_SUFFIXES):
        # ADR-954：HWPX 文档与 TCX 同
        # 口径预扫分类单点，无正文/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"HWPX 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文档读不出文字）"
            )
        return "hwpx", None
    if lowered.endswith(SCRIBUS_SUFFIXES):
        # ADR-956：Scribus 文档与
        # HWPX 同口径预扫分类单点，
        # 无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Scribus 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与正文，损坏或只有题名"
                "没有正文的文档读不出文字）"
            )
        return "scribus", None
    if lowered.endswith(KRITA_SUFFIXES):
        # ADR-957：Krita 文档与
        # Scribus 同口径预扫分类单
        # 点，无文字形状/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Krita 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与文字形状，损坏或只有图层"
                "没有文字形状的文档读不出文字）"
            )
        return "krita", None
    if lowered.endswith(KICAD_SUFFIXES):
        # ADR-958：KiCad 设计文件与
        # Krita 同口径预扫分类单点，
        # 无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"KiCad 设计文件里没有可导入的文本: {_echo(arg)}"
                "（抽题名与文字标签，损坏或只有标题栏"
                "没有正文的设计文件读不出文字）"
            )
        return "kicad", None
    if lowered.endswith(FREECAD_SUFFIXES):
        # ADR-959：FreeCAD 文档与
        # KiCad 同口径预扫分类单点，
        # 无正文/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FreeCAD 文档里没有可导入的文本: {_echo(arg)}"
                "（抽标签与标注文字，损坏或只有几何"
                "没有文字的文档读不出文字）"
            )
        return "freecad", None
    if lowered.endswith(GIMP_SUFFIXES):
        # ADR-960：GIMP 文档与
        # FreeCAD 同口径预扫分类单
        # 点，无文字图层/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GIMP 文档里没有可导入的文本: {_echo(arg)}"
                "（抽注释与文字图层，损坏或只有像素"
                "没有文字图层的文档读不出文字）"
            )
        return "gimp", None
    if lowered.endswith(IDML_SUFFIXES):
        # ADR-961：IDML 文档与 GIMP
        # 同口径预扫分类单点，无故
        # 事正文/坏包明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"InDesign IDML 文档里没有可导入的文本: {_echo(arg)}"
                "（抽题名与故事正文，损坏或只有母版页"
                "没有故事正文的文档读不出文字）"
            )
        return "idml", None
    if lowered.endswith(ILLUSTRATOR_SUFFIXES):
        # ADR-962：Illustrator 文档
        # 与 IDML 同口径预扫分类单
        # 点，无画板文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Illustrator 文档里没有可导入的文本: {_echo(arg)}"
                "（抽画板文字，损坏、未勾 PDF 兼容"
                "或文字已转曲的文档读不出文字）"
            )
        return "illustrator", None
    if lowered.endswith(MMAP_SUFFIXES):
        # ADR-963：MindManager 导图与
        # Illustrator 同口径预扫分类
        # 单点，无主题文字/坏包明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MindManager 导图里没有可导入的文本: {_echo(arg)}"
                "（抽主题与备注，损坏或没有主题"
                "文字的导图读不出文字）"
            )
        return "mmap", None
    if lowered.endswith(SMMX_SUFFIXES):
        # ADR-964：SimpleMind 导图与
        # MindManager 同口径预扫分类
        # 单点，无主题文字/坏包明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SimpleMind 导图里没有可导入的文本: {_echo(arg)}"
                "（抽主题与备注，损坏或没有主题"
                "文字的导图读不出文字）"
            )
        return "smmx", None
    if lowered.endswith(CXL_SUFFIXES):
        # ADR-965：CmapTools 概念图
        # 与 SimpleMind 同口径预扫分
        # 类单点，无概念文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CmapTools 概念图里没有可导入的文本: {_echo(arg)}"
                "（抽命题与概念，损坏或没有概念"
                "文字的概念图读不出文字）"
            )
        return "cxl", None
    if lowered.endswith(GEXF_SUFFIXES):
        # ADR-966：GEXF 图与
        # CmapTools 同口径预扫分类
        # 单点，无节点/边文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GEXF 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "gexf", None
    if lowered.endswith(XGMML_SUFFIXES):
        # ADR-967：XGMML 图与 GEXF
        # 同口径预扫分类单点，无节
        # 点/边文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XGMML 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "xgmml", None
    if lowered.endswith(TGF_SUFFIXES):
        # ADR-968：TGF 图与 XGMML
        # 同口径预扫分类单点，无节
        # 点/边文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TGF 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "tgf", None
    if lowered.endswith(GV_SUFFIXES):
        # ADR-969：Graphviz 图与
        # TGF 同口径预扫分类单点，
        # 无节点/边文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Graphviz 图里没有可导入的文本: {_echo(arg)}"
                "（抽图题与节点/边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "gv", None
    if lowered.endswith(PAJEK_SUFFIXES):
        # ADR-970：Pajek 图与
        # Graphviz 同口径预扫分类
        # 单点，无节点/边文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Pajek 图里没有可导入的文本: {_echo(arg)}"
                "（抽网络题与节点/边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "pajek", None
    if lowered.endswith(SIF_SUFFIXES):
        # ADR-971：SIF 图与 Pajek
        # 同口径预扫分类单点，无节
        # 点文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SIF 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与关系，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "sif", None
    if lowered.endswith(LEDA_SUFFIXES):
        # ADR-972：LEDA 图与 SIF
        # 同口径预扫分类单点，无节
        # 点文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"LEDA 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "leda", None
    if lowered.endswith(TULIP_SUFFIXES):
        # ADR-973：Tulip 图与 LEDA
        # 同口径预扫分类单点，无节
        # 点文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Tulip 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "tulip", None
    if lowered.endswith(GDF_SUFFIXES):
        # ADR-974：GUESS 图与 Tulip
        # 同口径预扫分类单点，无节
        # 点文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GUESS 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与边标签，损坏或没有节点"
                "文字的图读不出文字）"
            )
        return "gdf", None
    if lowered.endswith(DL_SUFFIXES):
        # ADR-975：UCINET DL 图与
        # GUESS 同口径预扫分类单
        # 点，无标签文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"UCINET DL 图里没有可导入的文本: {_echo(arg)}"
                "（抽标签与关系，损坏或没有标签"
                "文字的图读不出文字）"
            )
        return "dl", None
    if lowered.endswith(PUML_SUFFIXES):
        # ADR-976：PlantUML 图与
        # UCINET DL 同口径预扫分
        # 类单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PlantUML 图里没有可导入的文本: {_echo(arg)}"
                "（抽参与者与消息，损坏或没有可抽"
                "文字的图读不出文字）"
            )
        return "puml", None
    if lowered.endswith(MMD_SUFFIXES):
        # ADR-977：Mermaid 图与
        # PlantUML 同口径预扫分类
        # 单点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Mermaid 图里没有可导入的文本: {_echo(arg)}"
                "（抽节点与消息，损坏或没有可抽"
                "文字的图读不出文字）"
            )
        return "mmd", None
    if lowered.endswith(D2_SUFFIXES):
        # ADR-978：D2 图与
        # Mermaid 同口径预扫分类
        # 单点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"D2 图里没有可导入的文本: {_echo(arg)}"
                "（抽形状与连线，损坏或没有可抽"
                "文字的图读不出文字）"
            )
        return "d2", None
    if lowered.endswith(BPMN_SUFFIXES):
        # ADR-979：BPMN 图与 D2
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BPMN 图里没有可导入的文本: {_echo(arg)}"
                "（抽流程与节点/连线，损坏或没有可抽"
                "文字的图读不出文字）"
            )
        return "bpmn", None
    if lowered.endswith(DMN_SUFFIXES):
        # ADR-980：DMN 决策模型
        # 与 BPMN 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DMN 决策模型里没有可导入的文本: {_echo(arg)}"
                "（抽决策与规则，损坏或没有可抽"
                "文字的模型读不出文字）"
            )
        return "dmn", None
    if lowered.endswith(CMMN_SUFFIXES):
        # ADR-981：CMMN 案例模型
        # 与 DMN 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CMMN 案例模型里没有可导入的文本: {_echo(arg)}"
                "（抽案例与准则，损坏或没有可抽"
                "文字的模型读不出文字）"
            )
        return "cmmn", None
    if lowered.endswith(ARCHIMATE_SUFFIXES):
        # ADR-982：ArchiMate 架
        # 构模型与 CMMN 同口径预
        # 扫分类单点，无可抽文字
        # /坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ArchiMate 架构模型里没有可导入的文本: {_echo(arg)}"
                "（抽元素与关系，损坏或没有可抽"
                "文字的模型读不出文字）"
            )
        return "archimate", None
    if lowered.endswith(XMI_SUFFIXES):
        # ADR-983：UML XMI 模型
        # 与 ArchiMate 同口径预扫
        # 分类单点，无可抽文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"UML XMI 模型里没有可导入的文本: {_echo(arg)}"
                "（抽元素与关系，损坏或没有可抽"
                "文字的模型读不出文字）"
            )
        return "xmi", None
    if lowered.endswith(ECORE_SUFFIXES):
        # ADR-984：EMF Ecore 元
        # 模型与 XMI 同口径预扫分
        # 类单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EMF Ecore 元模型里没有可导入的文本: {_echo(arg)}"
                "（抽包/类/成员，损坏或没有可抽"
                "文字的元模型读不出文字）"
            )
        return "ecore", None
    if lowered.endswith(OWL_SUFFIXES):
        # ADR-985：OWL 本体与
        # Ecore 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OWL 本体里没有可导入的文本: {_echo(arg)}"
                "（抽实体与关系，损坏或没有可抽"
                "文字的本体读不出文字）"
            )
        return "owl", None
    if lowered.endswith(TTL_SUFFIXES):
        # ADR-986：Turtle RDF
        # 与 OWL 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Turtle RDF 里没有可导入的文本: {_echo(arg)}"
                "（抽主体与关系，损坏或没有可抽"
                "文字的 RDF 读不出文字）"
            )
        return "ttl", None
    if lowered.endswith(JSONLD_SUFFIXES):
        # ADR-987：JSON-LD 与
        # Turtle 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JSON-LD 里没有可导入的文本: {_echo(arg)}"
                "（抽主体与关系，损坏或没有可抽"
                "文字的 JSON-LD 读不出文字）"
            )
        return "jsonld", None
    if lowered.endswith(NT_SUFFIXES):
        # ADR-988：N-Triples/
        # N-Quads 与 JSON-LD 同
        # 口径预扫分类单点，无
        # 可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"N-Triples/N-Quads 里没有可导入的文本: {_echo(arg)}"
                "（抽主体与关系，损坏或没有可抽"
                "文字的 RDF 读不出文字）"
            )
        return "nt", None
    if lowered.endswith(TRIG_SUFFIXES):
        # ADR-989：TriG 与
        # N-Triples/N-Quads 同
        # 口径预扫分类单点，无
        # 可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TriG 里没有可导入的文本: {_echo(arg)}"
                "（抽主体与关系，损坏或没有可抽"
                "文字的 RDF 读不出文字）"
            )
        return "trig", None
    if lowered.endswith(SPARQL_SUFFIXES):
        # ADR-990：SPARQL 与
        # TriG 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SPARQL 里没有可导入的文本: {_echo(arg)}"
                "（抽变量与三元组模式，损坏或没有"
                "可抽文字的查询读不出文字）"
            )
        return "sparql", None
    if lowered.endswith(GRAPHQL_SUFFIXES):
        # ADR-991：GraphQL 与
        # SPARQL 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GraphQL 里没有可导入的文本: {_echo(arg)}"
                "（抽类型与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "graphql", None
    if lowered.endswith(PROTO_SUFFIXES):
        # ADR-992：Protobuf 与
        # GraphQL 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Protobuf 里没有可导入的文本: {_echo(arg)}"
                "（抽消息与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "proto", None
    if lowered.endswith(THRIFT_SUFFIXES):
        # ADR-993：Thrift 与
        # Protobuf 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Thrift 里没有可导入的文本: {_echo(arg)}"
                "（抽结构体与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "thrift", None
    if lowered.endswith(CAPNP_SUFFIXES):
        # ADR-994：Cap'n Proto
        # 与 Thrift 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Cap'n Proto 里没有可导入的文本: {_echo(arg)}"
                "（抽结构体与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "capnp", None
    if lowered.endswith(FBS_SUFFIXES):
        # ADR-995：FlatBuffers
        # 与 Cap'n Proto 同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FlatBuffers 里没有可导入的文本: {_echo(arg)}"
                "（抽表与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "fbs", None
    if lowered.endswith(AVRO_SUFFIXES):
        # ADR-996：Avro 与
        # FlatBuffers 同口径预
        # 扫分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Avro 里没有可导入的文本: {_echo(arg)}"
                "（抽记录与字段，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "avro", None
    if lowered.endswith(XSD_SUFFIXES):
        # ADR-998：XML Schema
        # 与 Avro 同口径预扫分
        # 类单点，无可抽文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XML Schema 里没有可导入的文本: {_echo(arg)}"
                "（抽元素与类型，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "xsd", None
    if lowered.endswith(RNG_SUFFIXES):
        # ADR-999：RELAX NG
        # 与 XML Schema 同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"RELAX NG 里没有可导入的文本: {_echo(arg)}"
                "（抽定义与元素，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "rng", None
    if lowered.endswith(SCH_SUFFIXES):
        # ADR-1000：Schematron
        # 与 RELAX NG 同口径预
        # 扫分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Schematron 里没有可导入的文本: {_echo(arg)}"
                "（抽规则与断言，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "sch", None
    if lowered.endswith(DTD_SUFFIXES):
        # ADR-1001：DTD 与
        # Schematron 同口径预
        # 扫分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DTD 里没有可导入的文本: {_echo(arg)}"
                "（抽元素与属性，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "dtd", None
    if lowered.endswith(RNC_SUFFIXES):
        # ADR-1002：RNC 与 DTD
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"RELAX NG 紧凑语法里没有可导入的文本: {_echo(arg)}"
                "（抽定义与元素，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "rnc", None
    if lowered.endswith(YANG_SUFFIXES):
        # ADR-1003：YANG 与 RNC
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"YANG 里没有可导入的文本: {_echo(arg)}"
                "（抽模块与叶，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "yang", None
    if lowered.endswith(ASN1_SUFFIXES):
        # ADR-1004：ASN.1 与
        # YANG 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ASN.1 里没有可导入的文本: {_echo(arg)}"
                "（抽模块与定义，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "asn1", None
    if lowered.endswith(WSDL_SUFFIXES):
        # ADR-1005：WSDL 与
        # ASN.1 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"WSDL 里没有可导入的文本: {_echo(arg)}"
                "（抽消息与操作，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "wsdl", None
    if lowered.endswith(XSLT_SUFFIXES):
        # ADR-1006：XSLT 与
        # WSDL 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XSLT 里没有可导入的文本: {_echo(arg)}"
                "（抽模板与指令，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "xslt", None
    if lowered.endswith(XPROC_SUFFIXES):
        # ADR-1007：XProc 与
        # XSLT 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XProc 里没有可导入的文本: {_echo(arg)}"
                "（抽步骤与端口，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "xproc", None
    if lowered.endswith(XQUERY_SUFFIXES):
        # ADR-1008：XQuery 与
        # XProc 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XQuery 里没有可导入的文本: {_echo(arg)}"
                "（抽声明与子句，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "xquery", None
    if lowered.endswith(SCXML_SUFFIXES):
        # ADR-1009：SCXML 与
        # XQuery 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SCXML 里没有可导入的文本: {_echo(arg)}"
                "（抽状态与转换，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "scxml", None
    if lowered.endswith(VXML_SUFFIXES):
        # ADR-1010：VoiceXML 与
        # SCXML 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"VoiceXML 里没有可导入的文本: {_echo(arg)}"
                "（抽对话与提示，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "vxml", None
    if lowered.endswith(GRXML_SUFFIXES):
        # ADR-1011：SRGS 语法与
        # VoiceXML 同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SRGS 语法里没有可导入的文本: {_echo(arg)}"
                "（抽规则与择一，损坏或没有"
                "可抽文字的文档读不出文字）"
            )
        return "grxml", None
    if lowered.endswith(SSML_SUFFIXES):
        # ADR-1012：SSML 语音
        # 合成与 SRGS 语法同口
        # 径预扫分类单点，无可
        # 抽文字/坏文件明说退
        # 出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SSML 语音合成里没有可导入的文本: {_echo(arg)}"
                "（抽朗读文字与标注，损坏或没有"
                "朗读文字的文档读不出文字）"
            )
        return "ssml", None
    if lowered.endswith(EMMA_SUFFIXES):
        # ADR-1013：EMMA 多模
        # 态标注与 SSML 语音合
        # 成同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EMMA 多模态标注里没有可导入的文本: {_echo(arg)}"
                "（抽解释与标注，损坏或没有"
                "解释内容的文档读不出文字）"
            )
        return "emma", None
    if lowered.endswith(SMIL_SUFFIXES):
        # ADR-1014：SMIL 多媒
        # 体演示与 EMMA 多模态
        # 标注同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SMIL 多媒体演示里没有可导入的文本: {_echo(arg)}"
                "（抽媒体与时序，损坏或没有"
                "媒体内容的文档读不出文字）"
            )
        return "smil", None
    if lowered.endswith(MATHML_SUFFIXES):
        # ADR-1015：MathML 数
        # 学公式与 SMIL 多媒体
        # 演示同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MathML 数学公式里没有可导入的文本: {_echo(arg)}"
                "（抽公式，损坏或没有"
                "公式内容的文档读不出文字）"
            )
        return "mathml", None
    if lowered.endswith(INKML_SUFFIXES):
        # ADR-1016：InkML 数
        # 字墨迹与 MathML 数学
        # 公式同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"InkML 数字墨迹里没有可导入的文本: {_echo(arg)}"
                "（抽标注与笔迹，损坏或没有"
                "笔迹的文档读不出文字）"
            )
        return "inkml", None
    if lowered.endswith(N3_SUFFIXES):
        # ADR-1017：Notation3
        # 规则与 InkML 数字墨迹
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Notation3 规则里没有可导入的文本: {_echo(arg)}"
                "（抽规则与关系，损坏或没有"
                "三元组的文档读不出文字）"
            )
        return "n3", None
    if lowered.endswith(RIF_SUFFIXES):
        # ADR-1018：RIF 规则与
        # Notation3 规则同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"RIF 规则里没有可导入的文本: {_echo(arg)}"
                "（抽规则，损坏或没有"
                "sentence 的文档读不出文字）"
            )
        return "rif", None
    if lowered.endswith(OFN_SUFFIXES):
        # ADR-1019：OWL 本体与
        # RIF 规则同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OWL 本体里没有可导入的文本: {_echo(arg)}"
                "（抽声明与公理，损坏或没有"
                "公理的文档读不出文字）"
            )
        return "ofn", None
    if lowered.endswith(OBO_SUFFIXES):
        # ADR-1020：OBO 本体与
        # OWL 本体同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OBO 本体里没有可导入的文本: {_echo(arg)}"
                "（抽术语与关系，损坏或没有"
                "术语段的文档读不出文字）"
            )
        return "obo", None
    if lowered.endswith(SHEX_SUFFIXES):
        # ADR-1021：ShEx 形状与
        # OBO 本体同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ShEx 形状里没有可导入的文本: {_echo(arg)}"
                "（抽形状与三元组约束，损坏或没有"
                "形状声明的文档读不出文字）"
            )
        return "shex", None
    if lowered.endswith(OMN_SUFFIXES):
        # ADR-1022：Manchester 本体与
        # ShEx 形状同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Manchester 本体里没有可导入的文本: {_echo(arg)}"
                "（抽帧与关系，损坏或没有"
                "帧的文档读不出文字）"
            )
        return "omn", None
    if lowered.endswith(OWX_SUFFIXES):
        # ADR-1023：OWL/XML 本体与
        # Manchester 本体同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"OWL/XML 本体里没有可导入的文本: {_echo(arg)}"
                "（抽声明与公理，损坏或没有"
                "声明与公理的文档读不出文字）"
            )
        return "owx", None
    if lowered.endswith(CLP_SUFFIXES):
        # ADR-1024：CLIPS 规则与
        # OWL/XML 本体同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CLIPS 规则里没有可导入的文本: {_echo(arg)}"
                "（抽模板与规则，损坏或没有"
                "构造的文档读不出文字）"
            )
        return "clp", None
    if lowered.endswith(DRL_SUFFIXES):
        # ADR-1025：Drools 规则与
        # CLIPS 规则同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Drools 规则里没有可导入的文本: {_echo(arg)}"
                "（抽类型与规则，损坏或没有"
                "构造的文档读不出文字）"
            )
        return "drl", None
    if lowered.endswith(PROLOG_SUFFIXES):
        # ADR-1026：Prolog 规则与
        # Drools 规则同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Prolog 规则里没有可导入的文本: {_echo(arg)}"
                "（抽事实与规则，损坏或没有"
                "子句的文档读不出文字）"
            )
        return "prolog", None
    if lowered.endswith(MZN_SUFFIXES):
        # ADR-1027：MiniZinc 模型与
        # Prolog 规则同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MiniZinc 约束模型里没有可导入的文本: {_echo(arg)}"
                "（抽声明与约束，损坏或没有"
                "约束求解定义的文档读不出文字）"
            )
        return "mzn", None
    if lowered.endswith(LP_SUFFIXES):
        # ADR-1028：ASP 程序与
        # MiniZinc 模型同口径预
        # 扫分类单点，无可抽文字/
        # 坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ASP 回答集程序里没有可导入的文本: {_echo(arg)}"
                "（抽事实与规则，损坏或没有"
                "规则约束选择的文档读不出文字）"
            )
        return "lp", None
    if lowered.endswith(SMT2_SUFFIXES):
        # ADR-1029：SMT-LIB
        # 问题与 ASP 程序同口
        # 径预扫分类单点，无
        # 可抽文字/坏文件明说
        # 明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SMT-LIB 约束问题里没有可导入的文本: {_echo(arg)}"
                "（抽声明与断言，损坏或没有"
                "断言的文档读不出文字）"
            )
        return "smt2", None
    if lowered.endswith(TPTP_SUFFIXES):
        # ADR-1030：TPTP
        # 问题与 SMT-LIB 问题
        # 同口径预扫分类单
        # 点，无可抽文字/坏
        # 文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TPTP 定理证明问题里没有可导入的文本: {_echo(arg)}"
                "（抽标注公式，损坏或没有"
                "公式的文档读不出文字）"
            )
        return "tptp", None
    if lowered.endswith(TLA_SUFFIXES):
        # ADR-1031：TLA+ 规约与 TPTP 问题同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TLA+ 规约里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "tla", None
    if lowered.endswith(ALS_SUFFIXES):
        # ADR-1032：Alloy 规约与 TLA+ 规约同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Alloy 规约里没有可导入的文本: {_echo(arg)}"
                "（抽签名与断言，损坏或没有"
                "声明的文档读不出文字）"
            )
        return "als", None
    if lowered.endswith(PML_SUFFIXES):
        # ADR-1033：Promela 规约与 Alloy 规约同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Promela 规约里没有可导入的文本: {_echo(arg)}"
                "（抽进程与性质，损坏或没有"
                "进程的文档读不出文字）"
            )
        return "pml", None
    if lowered.endswith(SMV_SUFFIXES):
        # ADR-1034：NuSMV 模型与 Promela 规约同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"NuSMV 模型里没有可导入的文本: {_echo(arg)}"
                "（抽模块与性质，损坏或没有"
                "模块的文档读不出文字）"
            )
        return "smv", None
    if lowered.endswith(PRISM_SUFFIXES):
        # ADR-1035：PRISM 模型与 NuSMV 模型同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PRISM 模型里没有可导入的文本: {_echo(arg)}"
                "（抽模块与命令，损坏或没有"
                "模块的文档读不出文字）"
            )
        return "prism", None
    if lowered.endswith(MCRL2_SUFFIXES):
        # ADR-1036：mCRL2 规约与 PRISM 模型同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"mCRL2 规约里没有可导入的文本: {_echo(arg)}"
                "（抽进程与方程，损坏或没有"
                "进程的文档读不出文字）"
            )
        return "mcrl2", None
    if lowered.endswith(CSP_SUFFIXES):
        # ADR-1037：CSP 规约与 mCRL2 规约同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CSP 规约里没有可导入的文本: {_echo(arg)}"
                "（抽通道与定义，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "csp", None
    if lowered.endswith(LEAN_SUFFIXES):
        # ADR-1038：Lean 证明与 CSP 规约同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Lean 证明里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "lean", None
    if lowered.endswith(COQ_SUFFIXES):
        # ADR-1039：Coq 证明与 Lean 证明同口径预扫分类单点，
        # 无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Coq 证明里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "coq", None
    if lowered.endswith(ISABELLE_SUFFIXES):
        # ADR-1040：Isabelle 证明与 Coq 证明同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Isabelle 证明里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "isabelle", None
    if lowered.endswith(AGDA_SUFFIXES):
        # ADR-1041：Agda 证明与 Isabelle 证明同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Agda 证明里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "agda", None
    if lowered.endswith(IDRIS_SUFFIXES):
        # ADR-1042：Idris 程序与 Agda 证明同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Idris 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "idris", None
    if lowered.endswith(DAFNY_SUFFIXES):
        # ADR-1043：Dafny 程序与 Idris 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Dafny 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "dafny", None
    if lowered.endswith(FSTAR_SUFFIXES):
        # ADR-1044：F* 程序与 Dafny 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"F* 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "fstar", None
    if lowered.endswith(ATS_SUFFIXES):
        # ADR-1045：ATS 程序与 F* 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ATS 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "ats", None
    if lowered.endswith(PVS_SUFFIXES):
        # ADR-1046：PVS 理论与 ATS 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PVS 理论里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "pvs", None
    if lowered.endswith(BPL_SUFFIXES):
        # ADR-1047：Boogie 程序与 PVS 理论同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Boogie 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "bpl", None
    if lowered.endswith(VPR_SUFFIXES):
        # ADR-1048：Viper 程序与 Boogie 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Viper 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "vpr", None
    if lowered.endswith(MLW_SUFFIXES):
        # ADR-1049：Why3 程序与 Viper 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Why3 程序里没有可导入的文本: {_echo(arg)}"
                "（抽定义与定理，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "mlw", None
    if lowered.endswith(MAUDE_SUFFIXES):
        # ADR-1050：Maude 规约与 Why3 程序同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Maude 规约里没有可导入的文本: {_echo(arg)}"
                "（抽模块与方程，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "maude", None
    if lowered.endswith(K_SUFFIXES):
        # ADR-1051：K 规约与 Maude 规约同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"K 规约里没有可导入的文本: {_echo(arg)}"
                "（抽模块与规则，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "k", None
    if lowered.endswith(B_MACHINE_SUFFIXES):
        # ADR-1052：B 机器与 K 规约同口径预扫分类
        # 单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"B 机器里没有可导入的文本: {_echo(arg)}"
                "（抽子句与操作，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "bmachine", None
    if lowered.endswith(VDMSL_SUFFIXES):
        # ADR-1053：VDM-SL 规约与 B 机器同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"VDM-SL 规约里没有可导入的文本: {_echo(arg)}"
                "（抽定义节，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "vdmsl", None
    if lowered.endswith(LUSTRE_SUFFIXES):
        # ADR-1054：Lustre 程序与 VDM-SL 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Lustre 程序里没有可导入的文本: {_echo(arg)}"
                "（抽顶层单元，损坏或没有"
                "定义的文档读不出文字）"
            )
        return "lustre", None
    if lowered.endswith(XTA_SUFFIXES):
        # ADR-1055：UPPAAL 模型与 Lustre 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"UPPAAL 模型里没有可导入的文本: {_echo(arg)}"
                "（抽顶层单元，损坏或没有"
                "进程与系统的文档读不出文字）"
            )
        return "xta", None
    if lowered.endswith(PNML_SUFFIXES):
        # ADR-1056：Petri 网与 UPPAAL 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Petri 网里没有可导入的文本: {_echo(arg)}"
                "（抽网元素，损坏或没有"
                "库所变迁弧的文档读不出文字）"
            )
        return "pnml", None
    if lowered.endswith(EVENTB_SUFFIXES):
        # ADR-1057：Event-B 与 Petri 网同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Event-B 里没有可导入的文本: {_echo(arg)}"
                "（抽模型元素，损坏或没有"
                "事件或实质元素的文档读不出文字）"
            )
        return "eventb", None
    if lowered.endswith(SPTHY_SUFFIXES):
        # ADR-1058：Tamarin 与 Event-B 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Tamarin 里没有可导入的文本: {_echo(arg)}"
                "（抽顶层单元，损坏或没有"
                "规则的理论读不出文字）"
            )
        return "spthy", None
    if lowered.endswith(PV_SUFFIXES):
        # ADR-1059：ProVerif 与 Tamarin 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ProVerif 里没有可导入的文本: {_echo(arg)}"
                "（抽顶层声明，损坏或没有"
                "查询与进程的模型读不出文字）"
            )
        return "pv", None
    if lowered.endswith(EC_SUFFIXES):
        # ADR-1060：EasyCrypt 与 ProVerif 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EasyCrypt 里没有可导入的文本: {_echo(arg)}"
                "（抽顶层命令，损坏或没有"
                "引理与定义的理论读不出文字）"
            )
        return "ec", None
    if lowered.endswith(SPDL_SUFFIXES):
        # ADR-1061：Scyther 与 EasyCrypt 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Scyther 里没有可导入的文本: {_echo(arg)}"
                "（抽协议角色，损坏或没有"
                "协议与动作的描述读不出文字）"
            )
        return "spdl", None
    if lowered.endswith(HLPSL_SUFFIXES):
        # ADR-1062：HLPSL 与 Scyther 同口径预扫
        # 分类单点，无可抽文字/坏文件明说明退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"AVISPA 里没有可导入的文本: {_echo(arg)}"
                "（抽角色目标，损坏或没有"
                "角色与转移的规格读不出文字）"
            )
        return "hlpsl", None
    if lowered.endswith(VP_SUFFIXES):
        # ADR-1063：Verifpal 与 AVISPA 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Verifpal 里没有可导入的文本: {_echo(arg)}"
                "（抽主体消息查询，损坏或没有"
                "主体与消息/查询的模型读不出文字）"
            )
        return "vp", None
    if lowered.endswith(ANB_SUFFIXES):
        # ADR-1064：Alice & Bob 与 Verifpal 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Alice & Bob 里没有可导入的文本: {_echo(arg)}"
                "（抽类型知识动作目标，损坏或没有"
                "主体/知识/动作的模型读不出文字）"
            )
        return "anb", None
    if lowered.endswith(CV_SUFFIXES):
        # ADR-1065：CryptoVerif 与 Alice & Bob 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CryptoVerif 里没有可导入的文本: {_echo(arg)}"
                "（抽声明查询过程，损坏或没有"
                "查询/过程的模型读不出文字）"
            )
        return "cv", None
    if lowered.endswith(P_SUFFIXES):
        # ADR-1066：P语言 与 CryptoVerif 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"P语言里没有可导入的文本: {_echo(arg)}"
                "（抽事件机器规格，损坏或没有"
                "机器的模型读不出文字）"
            )
        return "p", None
    if lowered.endswith(DVE_SUFFIXES):
        # ADR-1067：DiVinE 与 P语言同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"DiVinE里没有可导入的文本: {_echo(arg)}"
                "（抽进程系统，损坏或没有"
                "进程/系统的模型读不出文字）"
            )
        return "dve", None
    if lowered.endswith(TTCN3_SUFFIXES):
        # ADR-1068：TTCN-3 与 DiVinE 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TTCN-3里没有可导入的文本: {_echo(arg)}"
                "（抽模块定义，损坏或没有"
                "实质定义的模块读不出文字）"
            )
        return "ttcn3", None
    if lowered.endswith(STRL_SUFFIXES):
        # ADR-1069：Esterel 与 TTCN-3 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Esterel里没有可导入的文本: {_echo(arg)}"
                "（抽模块声明与主体，损坏或没有"
                "声明/主体的模块读不出文字）"
            )
        return "strl", None
    if lowered.endswith(SDL_SUFFIXES):
        # ADR-1070：SDL 与 Esterel 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SDL里没有可导入的文本: {_echo(arg)}"
                "（抽系统进程状态，损坏或没有"
                "定义的规约读不出文字）"
            )
        return "sdl", None
    if lowered.endswith(MSC_SUFFIXES):
        # ADR-1071：MSC 与 SDL 同口径
        # 预扫分类单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MSC里没有可导入的文本: {_echo(arg)}"
                "（抽消息序列，损坏或没有"
                "消息图的文件读不出文字）"
            )
        return "msc", None
    if lowered.endswith(VDMPP_SUFFIXES):
        # ADR-1072：VDM++ 与 MSC 同口径
        # 预扫分类单点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"VDM++里没有可导入的文本: {_echo(arg)}"
                "（抽类定义，损坏或没有"
                "类的规约读不出文字）"
            )
        return "vdmpp", None
    if lowered.endswith(LOTOS_SUFFIXES):
        # ADR-1073：LOTOS 与 VDM++ 同口径
        # 预扫分类单点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"LOTOS里没有可导入的文本: {_echo(arg)}"
                "（抽规约行为，损坏或没有"
                "规约/进程/类型的文件读不出文字）"
            )
        return "lotos", None
    if lowered.endswith(CAFEOBJ_SUFFIXES):
        # ADR-1074：CafeOBJ 与 LOTOS
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CafeOBJ里没有可导入的文本: {_echo(arg)}"
                "（抽模块定义，损坏或没有"
                "模块的文件读不出文字）"
            )
        return "cafeobj", None
    if lowered.endswith(CASL_SUFFIXES):
        # ADR-1075：CASL 与 CafeOBJ
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CASL里没有可导入的文本: {_echo(arg)}"
                "（抽规约定义，损坏或没有"
                "规约的文件读不出文字）"
            )
        return "casl", None
    if lowered.endswith(RSL_SUFFIXES):
        # ADR-1076：RAISE 与 CASL
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"RAISE里没有可导入的文本: {_echo(arg)}"
                "（抽规约定义，损坏或没有"
                "规约的文件读不出文字）"
            )
        return "rsl", None
    if lowered.endswith(AADL_SUFFIXES):
        # ADR-1077：AADL 与 RAISE
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"AADL里没有可导入的文本: {_echo(arg)}"
                "（抽架构定义，损坏或没有"
                "架构的文件读不出文字）"
            )
        return "aadl", None
    if lowered.endswith(SYSML_SUFFIXES):
        # ADR-1078：SysML 与 AADL
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SysML里没有可导入的文本: {_echo(arg)}"
                "（抽模型定义，损坏或没有"
                "模型的文件读不出文字）"
            )
        return "sysml", None
    if lowered.endswith(G4_SUFFIXES):
        # ADR-1079：ANTLR 与 SysML
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ANTLR里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "g4", None
    if lowered.endswith(ABNF_SUFFIXES):
        # ADR-1080：ABNF 与 ANTLR
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ABNF里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "abnf", None
    if lowered.endswith(EBNF_SUFFIXES):
        # ADR-1081：EBNF 与 ABNF
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EBNF里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "ebnf", None
    if lowered.endswith(BNF_SUFFIXES):
        # ADR-1082：BNF 与 EBNF
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BNF里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "bnf", None
    if lowered.endswith(PEG_SUFFIXES):
        # ADR-1083：PEG 与 BNF
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PEG里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "peg", None
    if lowered.endswith(LARK_SUFFIXES):
        # ADR-1085：Lark 与 PEG
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Lark里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "lark", None
    if lowered.endswith(PEST_SUFFIXES):
        # ADR-1086：Pest 与 Lark
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Pest里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "pest", None
    if lowered.endswith(NEARLEY_SUFFIXES):
        # ADR-1087：Nearley 与 Pest
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Nearley里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "nearley", None
    if lowered.endswith(PEGGY_SUFFIXES):
        # ADR-1088：Peggy 与 Nearley
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Peggy里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "peggy", None
    if lowered.endswith(OHM_SUFFIXES):
        # ADR-1089：Ohm 与 Peggy
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Ohm里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "ohm", None
    if lowered.endswith(LANGIUM_SUFFIXES):
        # ADR-1090：Langium 与 Ohm
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Langium里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "langium", None
    if lowered.endswith(XTEXT_SUFFIXES):
        # ADR-1091：Xtext 与 Langium
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Xtext里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "xtext", None
    if lowered.endswith(TEXTX_SUFFIXES):
        # ADR-1092：textX 与 Xtext
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"textX里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "textx", None
    if lowered.endswith(JAVACC_SUFFIXES):
        # ADR-1093：JavaCC 与 textX
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JavaCC里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "javacc", None
    if lowered.endswith(CUP_SUFFIXES):
        # ADR-1094：CUP 与 JavaCC
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CUP里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "cup", None
    if lowered.endswith(JFLEX_SUFFIXES):
        # ADR-1095：JFlex 与 CUP
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JFlex里没有可导入的文本: {_echo(arg)}"
                "（抽词法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "jflex", None
    if lowered.endswith(BISON_SUFFIXES):
        # ADR-1096：Bison 与 JFlex
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Bison里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "bison", None
    if lowered.endswith(FLEX_SUFFIXES):
        # ADR-1097：Flex 与 Bison
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Flex里没有可导入的文本: {_echo(arg)}"
                "（抽词法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "flex", None
    if lowered.endswith(RE2C_SUFFIXES):
        # ADR-1098：re2c 与 Flex
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"re2c里没有可导入的文本: {_echo(arg)}"
                "（抽词法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "re2c", None
    if lowered.endswith(RAGEL_SUFFIXES):
        # ADR-1099：Ragel 与 re2c
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Ragel里没有可导入的文本: {_echo(arg)}"
                "（抽状态机规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "ragel", None
    if lowered.endswith(GPERF_SUFFIXES):
        # ADR-1100：gperf 与 Ragel
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"gperf里没有可导入的文本: {_echo(arg)}"
                "（抽关键词表，损坏或没有"
                "关键词的文件读不出文字）"
            )
        return "gperf", None
    if lowered.endswith(MENHIR_SUFFIXES):
        # ADR-1101：Menhir 与 gperf
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Menhir里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "menhir", None
    if lowered.endswith(OCAMLLEX_SUFFIXES):
        # ADR-1102：ocamllex 与 Menhir
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ocamllex里没有可导入的文本: {_echo(arg)}"
                "（抽词法规则，损坏或没有"
                "入口的文件读不出文字）"
            )
        return "ocamllex", None
    if lowered.endswith(JISON_SUFFIXES):
        # ADR-1103：Jison 与 ocamllex
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Jison里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "jison", None
    if lowered.endswith(ATG_SUFFIXES):
        # ADR-1104：Coco/R 与 Jison
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Coco/R里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "产生式的文件读不出文字）"
            )
        return "atg", None
    if lowered.endswith(SABLECC_SUFFIXES):
        # ADR-1105：SableCC 与 Coco/R
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SableCC里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "产生式的文件读不出文字）"
            )
        return "sablecc", None
    if lowered.endswith(LALRPOP_SUFFIXES):
        # ADR-1106：LALRPOP 与 SableCC
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"LALRPOP里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "lalrpop", None
    if lowered.endswith(BNFC_SUFFIXES):
        # ADR-1107：BNFC 与 LALRPOP
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BNFC里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "bnfc", None
    if lowered.endswith(SDF3_SUFFIXES):
        # ADR-1108：SDF3 与 BNFC
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SDF3里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "sdf3", None
    if lowered.endswith(RASCAL_SUFFIXES):
        # ADR-1109：Rascal 与 SDF3
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Rascal里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "rascal", None
    if lowered.endswith(ALEX_SUFFIXES):
        # ADR-1110：Alex 与 Rascal
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Alex里没有可导入的文本: {_echo(arg)}"
                "（抽词法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "alex", None
    if lowered.endswith(JJTREE_SUFFIXES):
        # ADR-1111：JJTree 与 Alex
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JJTree里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "jjtree", None
    if lowered.endswith(LEZER_SUFFIXES):
        # ADR-1112：Lezer 与 JJTree
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Lezer里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "lezer", None
    if lowered.endswith(LEMON_SUFFIXES):
        # ADR-1113：Lemon 与 Lezer
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Lemon里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "lemon", None
    if lowered.endswith(PEGEN_SUFFIXES):
        # ADR-1114：Pegen 与 Lemon
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Pegen里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "pegen", None
    if lowered.endswith(MARPA_SUFFIXES):
        # ADR-1115：Marpa 与 Pegen
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Marpa里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "marpa", None
    if lowered.endswith(PEGEX_SUFFIXES):
        # ADR-1116：Pegex 与 Marpa
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Pegex里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "pegex", None
    if lowered.endswith(TREETOP_SUFFIXES):
        # ADR-1117：Treetop 与 Pegex
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Treetop里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "treetop", None
    if lowered.endswith(CITRUS_SUFFIXES):
        # ADR-1118：Citrus 与 Treetop
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"Citrus里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "规则的文件读不出文字）"
            )
        return "citrus", None
    if lowered.endswith(JSGF_SUFFIXES):
        # ADR-1119：JSGF 与 Citrus
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"JSGF里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "公开规则的文件读不出文字）"
            )
        return "jsgf", None
    if lowered.endswith(FSG_SUFFIXES):
        # ADR-1120：FSG 与 JSGF
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FSG里没有可导入的文本: {_echo(arg)}"
                "（抽文法规则，损坏或没有"
                "可达终止状态的文件读不出文字）"
            )
        return "fsg", None
    if lowered.endswith(ARPA_SUFFIXES):
        # ADR-1121：ARPA 与 FSG
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ARPA里没有可导入的文本: {_echo(arg)}"
                "（抽语言模型，损坏或计数"
                "对不上的文件读不出文字）"
            )
        return "arpa", None
    if lowered.endswith(MLF_SUFFIXES):
        # ADR-1122：MLF 与 ARPA
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MLF里没有可导入的文本: {_echo(arg)}"
                "（抽主标注文件，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "mlf", None
    if lowered.endswith(CTM_SUFFIXES):
        # ADR-1123：CTM 与 MLF
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CTM里没有可导入的文本: {_echo(arg)}"
                "（抽时间标记转写，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "ctm", None
    if lowered.endswith(STM_SUFFIXES):
        # ADR-1124：STM 与 CTM
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"STM里没有可导入的文本: {_echo(arg)}"
                "（抽分段转写，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "stm", None
    if lowered.endswith(RTTM_SUFFIXES):
        # ADR-1126：RTTM 与 STM
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"RTTM里没有可导入的文本: {_echo(arg)}"
                "（抽说话人分段，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "rttm", None
    if lowered.endswith(UEM_SUFFIXES):
        # ADR-1127：UEM 与 RTTM
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"UEM里没有可导入的文本: {_echo(arg)}"
                "（抽评分区间，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "uem", None
    if lowered.endswith(TRN_SUFFIXES):
        # ADR-1128：TRN 与 UEM
        # 同口径预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TRN里没有可导入的文本: {_echo(arg)}"
                "（抽转写，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "trn", None
    if lowered.endswith(TEXTGRID_SUFFIXES):
        # ADR-1130：TextGrid 与
        # TRN 同口径预扫分类单点，
        # 无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TextGrid里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "textgrid", None
    if lowered.endswith(EAF_SUFFIXES):
        # ADR-1131：EAF 与
        # TextGrid 同口径预扫分
        # 类单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EAF里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "eaf", None
    if lowered.endswith(EXB_SUFFIXES):
        # ADR-1132：EXB 与 EAF
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EXB里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "exb", None
    if lowered.endswith(CHA_SUFFIXES):
        # ADR-1133：CHA 与 EXB
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CHA里没有可导入的文本: {_echo(arg)}"
                "（抽转写，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "cha", None
    if lowered.endswith(TRS_SUFFIXES):
        # ADR-1134：TRS 与 CHA
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TRS里没有可导入的文本: {_echo(arg)}"
                "（抽转写，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "trs", None
    if lowered.endswith(ANVIL_SUFFIXES):
        # ADR-1135：ANVIL 与 TRS
        # 同口径预扫分类单点，无可
        # 抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"ANVIL里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "anvil", None
    if lowered.endswith(LAB_SUFFIXES):
        # ADR-1136：HTK 标签与
        # ANVIL 同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"HTK 标签里没有可导入的文本: {_echo(arg)}"
                "（抽标签，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "lab", None
    if lowered.endswith(TIMIT_SUFFIXES):
        # ADR-1137：TIMIT 对齐与
        # LAB 同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TIMIT 对齐里没有可导入的文本: {_echo(arg)}"
                "（抽对齐，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "timit", None
    if lowered.endswith(FLEXTEXT_SUFFIXES):
        # ADR-1138：FLExText 与
        # TIMIT 同口径预扫分类
        # 单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FLExText 里没有可导入的文本: {_echo(arg)}"
                "（抽隔行对照，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "flextext", None
    if lowered.endswith(LIFT_SUFFIXES):
        # ADR-1139：LIFT 与
        # FLExText 同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"LIFT 里没有可导入的文本: {_echo(arg)}"
                "（抽词典，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "lift", None
    if lowered.endswith(SFM_SUFFIXES):
        # ADR-1140：SFM 与 LIFT
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明
        # 说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SFM 里没有可导入的文本: {_echo(arg)}"
                "（抽标记记录，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "sfm", None
    if lowered.endswith(CONLLU_SUFFIXES):
        # ADR-1141：CoNLL-U 与
        # SFM 同口径预扫分类单
        # 点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-U 里没有可导入的文本: {_echo(arg)}"
                "（抽标注句，损坏或形态"
                "对不上的文件读不出文字）"
            )
        return "conllu", None
    if lowered.endswith(BRAT_SUFFIXES):
        # ADR-1142：brat 与
        # CoNLL-U 同口径预扫分
        # 类单点，无可抽文字/坏
        # 文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"brat 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "brat", None
    if lowered.endswith(NAF_SUFFIXES):
        # ADR-1143：NAF 与 brat
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"NAF 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "naf", None
    if lowered.endswith(FOLIA_SUFFIXES):
        # ADR-1144：FoLiA 与 NAF
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FoLiA 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "folia", None
    if lowered.endswith(GATE_SUFFIXES):
        # ADR-1145：GATE 与 FoLiA
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GATE 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "gate", None
    if lowered.endswith(TCF_SUFFIXES):
        # ADR-1146：TCF 与 GATE
        # 同口径预扫分类单点，
        # 无可抽文字/坏文件明说
        # 退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TCF 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "tcf", None
    if lowered.endswith(CONLL_SUFFIXES):
        # ADR-1147：CoNLL 与 TCF
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conll", None
    if lowered.endswith(MRG_SUFFIXES):
        # ADR-1148：MRG 与 CoNLL
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MRG 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "mrg", None
    if lowered.endswith(CONLLX_SUFFIXES):
        # ADR-1149：CoNLL-X 与 MRG
        # 同口径预扫分类单点，无
        # 可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-X 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conllx", None
    if lowered.endswith(CONLL09_SUFFIXES):
        # ADR-1150：CoNLL-2009 与
        # CoNLL-X 同口径预扫分类
        # 单点，无可抽文字/坏文件
        # 明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-2009 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conll09", None
    if lowered.endswith(IOB_SUFFIXES):
        # ADR-1151：IOB 与
        # CoNLL-2009 同口径预扫
        # 分类单点，无可抽文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"IOB 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "iob", None
    if lowered.endswith(BIOES_SUFFIXES):
        # ADR-1152：BIOES/BILOU
        # 与 IOB 同口径预扫分类
        # 单点，无可抽文字/坏文
        # 件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BIOES/BILOU 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "bioes", None
    if lowered.endswith(CONLLUP_SUFFIXES):
        # ADR-1153：CoNLL-U Plus
        # 与 CoNLL-U 同口径预扫
        # 分类单点，无可抽文字/
        # 坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-U Plus 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conllup", None
    if lowered.endswith(CONLL03_SUFFIXES):
        # ADR-1154：CoNLL-2003
        # 与 CoNLL-U Plus 同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-2003 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conll03", None
    if lowered.endswith(CONLL12_SUFFIXES):
        # ADR-1155：CoNLL-2012
        # 与 CoNLL-2003 同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-2012 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conll12", None
    if lowered.endswith(PENMAN_SUFFIXES):
        # ADR-1156：PENMAN
        # 与 CoNLL-2012 同口径
        # 预扫分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PENMAN 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "penman", None
    if lowered.endswith(SDP_SUFFIXES):
        # ADR-1157：SDP 与
        # PENMAN 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SDP 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "sdp", None
    if lowered.endswith(BIO_SUFFIXES):
        # ADR-1158：BIO 与
        # SDP 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BIO 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "bio", None
    if lowered.endswith(BMES_SUFFIXES):
        # ADR-1159：BMES 与
        # BIO 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BMES 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "bmes", None
    if lowered.endswith(CONLL02_SUFFIXES):
        # ADR-1160：CoNLL-2002
        # 与 BMES 同口径预扫
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CoNLL-2002 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "conll02", None
    if lowered.endswith(M2_SUFFIXES):
        # ADR-1161：M2
        # 与 CoNLL-2002 同口径
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"M2 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "m2", None
    if lowered.endswith(A1A2_SUFFIXES):
        # ADR-1162：A1/A2
        # 与 M2 同口径
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"A1/A2 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "a1a2", None
    if lowered.endswith(PUBTATOR_SUFFIXES):
        # ADR-1163：PubTator
        # 与 A1/A2 同口径
        # 分类单点，无可抽文
        # 字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PubTator 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "pubtator", None
    if lowered.endswith(FASTA_SUFFIXES):
        # ADR-1164：FASTA
        # 与 PubTator 同口
        # 径分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FASTA 里没有可导入的文本: {_echo(arg)}"
                "（抽序列，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "fasta", None
    if lowered.endswith(FASTQ_SUFFIXES):
        # ADR-1165：FASTQ
        # 与 FASTA 同口径
        # 分类单点，无可抽
        # 文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FASTQ 里没有可导入的文本: {_echo(arg)}"
                "（抽测序，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "fastq", None
    if lowered.endswith(SAM_SUFFIXES):
        # ADR-1166：SAM 与 FASTQ 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"SAM 里没有可导入的文本: {_echo(arg)}"
                "（抽比对，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "sam", None
    if lowered.endswith(GFF3_SUFFIXES):
        # ADR-1167：GFF3 与 SAM 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GFF3 里没有可导入的文本: {_echo(arg)}"
                "（抽标注，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "gff3", None
    if lowered.endswith(BED_SUFFIXES):
        # ADR-1168：BED 与 GFF3 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"BED 里没有可导入的文本: {_echo(arg)}"
                "（抽区间，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "bed", None
    if lowered.endswith(GTF_SUFFIXES):
        # ADR-1169：GTF 与 BED 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GTF 里没有可导入的文本: {_echo(arg)}"
                "（抽注释，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "gtf", None
    if lowered.endswith(GENBANK_SUFFIXES):
        # ADR-1170：GenBank 与 GTF 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GenBank 里没有可导入的文本: {_echo(arg)}"
                "（抽序列，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "genbank", None
    if lowered.endswith(EMBL_SUFFIXES):
        # ADR-1171：EMBL 与 GenBank 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"EMBL 里没有可导入的文本: {_echo(arg)}"
                "（抽序列，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "embl", None
    if lowered.endswith(GFA_SUFFIXES):
        # ADR-1172：GFA 与 EMBL 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GFA 里没有可导入的文本: {_echo(arg)}"
                "（抽组装图，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "gfa", None
    if lowered.endswith(PDB_SUFFIXES):
        # ADR-1173：PDB 与 GFA 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PDB 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "pdb", None
    if lowered.endswith(XYZ_SUFFIXES):
        # ADR-1174：XYZ 与 PDB 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XYZ 里没有可导入的文本: {_echo(arg)}"
                "（抽坐标，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "xyz", None
    if lowered.endswith(MOL_SUFFIXES):
        # ADR-1175：MOL/SDF 与 XYZ 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MOL/SDF 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "mol", None
    if lowered.endswith(MOL2_SUFFIXES):
        # ADR-1176：MOL2 与 MOL/SDF 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"MOL2 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "mol2", None
    if lowered.endswith(CIF_SUFFIXES):
        # ADR-1177：CIF 与 MOL2 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CIF 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "cif", None
    if lowered.endswith(GRO_SUFFIXES):
        # ADR-1178：GRO 与 CIF 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"GRO 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "gro", None
    if lowered.endswith(PSF_SUFFIXES):
        # ADR-1179：PSF 与 GRO 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PSF 里没有可导入的文本: {_echo(arg)}"
                "（抽拓扑，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "psf", None
    if lowered.endswith(PRMTOP_SUFFIXES):
        # ADR-1180：PRMTOP 与 PSF 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PRMTOP 里没有可导入的文本: {_echo(arg)}"
                "（抽拓扑，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "prmtop", None
    if lowered.endswith(TOP_SUFFIXES):
        # ADR-1181：TOP 与 PRMTOP 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"TOP 里没有可导入的文本: {_echo(arg)}"
                "（抽拓扑，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "top", None
    if lowered.endswith(INPCRD_SUFFIXES):
        # ADR-1182：INPCRD 与 TOP 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"INPCRD 里没有可导入的文本: {_echo(arg)}"
                "（抽坐标，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "inpcrd", None
    if lowered.endswith(LAMMPS_SUFFIXES):
        # ADR-1183：LAMMPS 与 INPCRD 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"LAMMPS 里没有可导入的文本: {_echo(arg)}"
                "（抽轨迹，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "lammps", None
    if lowered.endswith(POSCAR_SUFFIXES):
        # ADR-1184：POSCAR 与 LAMMPS 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"POSCAR 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "poscar", None
    if lowered.endswith(XSF_SUFFIXES):
        # ADR-1185：XSF 与 POSCAR 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"XSF 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "xsf", None
    if lowered.endswith(CELL_SUFFIXES):
        # ADR-1186：CELL 与 XSF 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"CELL 里没有可导入的文本: {_echo(arg)}"
                "（抽结构，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "cell", None
    if lowered.endswith(PARAM_SUFFIXES):
        # ADR-1187：PARAM 与 CELL 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"PARAM 里没有可导入的文本: {_echo(arg)}"
                "（抽参数，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "param", None
    if lowered.endswith(FDF_SUFFIXES):
        # ADR-1188：FDF 与 PARAM 同口径预扫分类
        # 单点，无可抽文字/坏文件明说退出。
        document = Path(path)
        if not document.is_absolute():
            document = document.resolve()
        if not classify_import_urls([document.as_uri()]):
            return "", (
                f"FDF 里没有可导入的文本: {_echo(arg)}"
                "（抽输入，损坏或形态对"
                "不上的文件读不出文字）"
            )
        return "fdf", None
    if lowered.endswith(PACKAGE_SUFFIXES):
        # ADR-929：系统安装包与压缩包同口径预
        # 扫分类单点，坏包/无可收成员明说退出。
        package = Path(path)
        if not package.is_absolute():
            package = package.resolve()
        if not classify_import_urls([package.as_uri()]):
            return "", (
                f"安装包里没有可导入的文件: {_echo(arg)}"
                "（.deb/.rpm 只收包内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；zstd 载荷、"
                "损坏或无可收成员的包读不出）"
            )
        return "package", None
    if lowered.endswith(ISO_SUFFIXES):
        # ADR-930：ISO 镜像与压缩包同口径预扫
        # 分类单点，坏镜像/无可收成员明说退出。
        image = Path(path)
        if not image.is_absolute():
            image = image.resolve()
        if not classify_import_urls([image.as_uri()]):
            return "", (
                f"ISO 镜像里没有可导入的文件: {_echo(arg)}"
                "（.iso 只收镜像内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；纯 UDF、"
                "损坏或无可收成员的镜像读不出）"
            )
        return "iso", None
    if lowered.endswith(CAB_SUFFIXES):
        # ADR-931：Cabinet 包与压缩包同口径预扫
        # 分类单点，坏包/无可收成员明说退出。
        cabinet = Path(path)
        if not cabinet.is_absolute():
            cabinet = cabinet.resolve()
        if not classify_import_urls([cabinet.as_uri()]):
            return "", (
                f"Cabinet 包里没有可导入的文件: {_echo(arg)}"
                "（.cab 只收包内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；Quantum/LZX"
                " 压缩、损坏或无可收成员的包读不出）"
            )
        return "cab", None
    if lowered.endswith(XAR_SUFFIXES):
        # ADR-932：XAR 包与压缩包同口径预扫分类
        # 单点，坏包/无可收成员明说退出。
        package = Path(path)
        if not package.is_absolute():
            package = package.resolve()
        if not classify_import_urls([package.as_uri()]):
            return "", (
                f"XAR 包里没有可导入的文件: {_echo(arg)}"
                "（.pkg/.xar 只收包内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；未知编码、"
                "损坏或无可收成员的包读不出）"
            )
        return "xar", None
    if lowered.endswith(SEVENZIP_SUFFIXES):
        # ADR-933：7z 包与压缩包同口径预扫分类
        # 单点，坏包/无可收成员明说退出。
        package = Path(path)
        if not package.is_absolute():
            package = package.resolve()
        if not classify_import_urls([package.as_uri()]):
            return "", (
                f"7z 包里没有可导入的文件: {_echo(arg)}"
                "（.7z 只收包内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；加密、"
                "未知压缩、损坏或无可收成员的包读不出）"
            )
        return "sevenzip", None
    if lowered.endswith(AR_CPIO_SUFFIXES):
        # ADR-934：ar/cpio 归档与压缩包同口径预扫
        # 分类单点，坏包/无可收成员明说退出；
        # .cpio.gz 等压缩形先于单文件压缩判定。
        package = Path(path)
        if not package.is_absolute():
            package = package.resolve()
        if not classify_import_urls([package.as_uri()]):
            return "", (
                f"ar/cpio 归档里没有可导入的文件: {_echo(arg)}"
                "（.ar/.a/.cpio 只收归档内 .txt/.md/.markdown 文本、"
                ".ttf/.otf/.ttc 字体、.json 快照；thin ar、"
                "损坏或无可收成员的归档读不出）"
            )
        return "arcpio", None
    single_kind, _inner = single_compressed_kind(path)
    if single_kind:
        # ADR-868：单文件压缩预扫分类单点解压，坏流
        # 明说退出；按内层类封顶（一个文件一份）。
        single = Path(path)
        if not single.is_absolute():
            single = single.resolve()
        if not classify_import_urls([single.as_uri()]):
            return "", (
                f"压缩文件解不开或里面没有可导入的文件: {_echo(arg)}"
                "（认 .txt/.md/.markdown 文本、.ttf/.otf/.ttc 字体、.json 快照"
                "压缩一层 .gz/.bz2/.xz/.Z/.lzma）"
            )
        return single_kind, None
    for kind, suffixes in IMPORT_KIND_SUFFIXES.items():
        if lowered.endswith(suffixes):
            return kind, None
    return "", (
        f"不支持的文件类型: {_echo(arg)}"
        "（只支持 .txt/.md/.markdown 文本、.ttf/.otf/.ttc 字体、.json 快照、.epub 电子书、.docx/.docm/.dotx/.dotm/.odt/.ott/.pptx/.pptm/.potx/.potm/.ppsx/.ppsm/.odp/.otp/.xlsx/.xlsm/.xltx/.xltm/.ods/.ots/.odg/.otg/.fodt/.fodp/.fods/.fodg/.sxw/.stw/.sxg/.sxc/.stc/.sxi/.sti/.sxd/.std 办公文档、.html/.htm/.xhtml 网页、.rtf 富文本、.pdf、.srt/.vtt/.ass/.ssa/.ttml/.dfxp/.sbv/.smi/.sami 字幕、.lrc 歌词、.csv/.tsv 表格、.eml/.mbox 邮件、.fb2 电子书、.mhtml/.mht/.webarchive 网页存档、.ipynb 笔记本、.xmind/.mm/.opml 大纲/思维导图、.po/.pot 翻译文件、.bib/.ris/.nbib 文献库、.ics/.ical/.vcf/.vcard 日历/名片、.tex/.org/.rst/.adoc/.asciidoc 标记文本、.fountain/.fdx 剧本、.mid/.midi/.kar MIDI 歌词、.ofd OFD 版式文档、.mobi/.azw/.azw3/.prc 电子书、.xliff/.xlf/.sdlxliff/.tmx 翻译文件、.rss/.atom/.rdf 订阅源、.enex 笔记导出、.xps/.oxps XPS 版式文档、.apkg/.colpkg Anki 卡组、.doc/.dot/.xls/.xlt/.ppt/.pps 旧版办公文档、.msg Outlook 邮件、.vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm Visio 绘图、.drawio/.dio/.excalidraw/.svg/.svgz 图表、.dxf CAD 图纸、.kml/.kmz/.gpx 地理标注、.m3u/.m3u8/.pls/.cue/.xspf/.asx/.wax/.wvx/.wmx 播放列表、.musicxml/.mxl/.mscz/.mscx 乐谱、.resx/.strings/.arb/.ftl/.mo 本地化翻译、.ps/.eps/.epsf PostScript、.mp3/.flac/.ogg/.oga/.opus/.spx/.m4a/.m4b/.aac/.wav/.wave/.aif/.aiff/.aifc/.wma/.ape/.mpc/.wv/.tta/.ofr/.ofs/.tak/.dsf/.dff 音频、.mp4/.m4v/.mov/.qt/.mkv/.webm/.avi/.divx/.wmv/.asf/.flv/.f4v/.3gp/.3g2 视频、.jpg/.jpeg/.jpe/.jfif/.png/.gif/.webp/.tif/.tiff/.heic/.heif/.hif/.avif/.jxl/.jp2/.j2k/.psd/.psb/.dng/.cr2/.nef/.nrw/.arw/.srf/.sr2/.pef/.srw/.orf/.rw2/.raf 图片、.obj/.stl/.ply/.gltf/.glb/.dae/.3mf/.amf/.x3d/.wrl/.vrml/.step/.stp/.iges/.igs/.ifc/.3ds/.lwo/.usda/.usdz 3D 模型、.sketch/.xd/.bmml 设计稿、.canvas/.tldr 白板、.sqlite/.sqlite3/.db 数据库、.xml/.jsonl/.ndjson/.yaml/.yml/.toml/.ini/.cfg 结构化数据、.plist/.properties/.desktop/.directory/.reg/.inf/.service 平台条目、.deb/.rpm 系统安装包、.iso ISO 镜像、.cab Cabinet 包、.pkg/.xar XAR 包、.7z 7z 包、.ar/.a/.cpio ar/cpio 归档、文件夹或压缩包）"
    )


def evaluate_cli_args(
    args: list[str],
    version: str,
    classify_repo_url: Callable[[str], str] | None = None,
) -> CliDecision:
    """判定 argv[1:]：放行 GUI，或给出退出码与输出。"""
    index = 0
    open_files: list[str] = []
    kind_counts: dict[str, int] = {}
    positional_only = False
    while index < len(args):
        arg = args[index]
        if not positional_only and arg in _HELP_FLAGS:
            return CliDecision(exit_code=0, stdout=usage_text(version))
        if not positional_only and arg in _VERSION_FLAGS:
            return CliDecision(exit_code=0, stdout=f"typetype {version}\n")
        if not positional_only and arg == "--":
            positional_only = True
            index += 1
            continue
        if not positional_only and arg.startswith("-") and arg != "-":
            name, eq, _value = arg.lstrip("-").partition("=")
            if name in _QT_FLAG_OPTIONS and not eq:
                index += 1
                continue
            if name in _QT_VALUE_OPTIONS:
                if eq:
                    index += 1
                    continue
                if index + 1 >= len(args):
                    return _error(version, f"选项 {_echo(arg)} 缺少参数值")
                index += 2
                continue
            return _error(version, f"未知选项: {_echo(arg)}")
        # 位置参数：导入文件/文件夹（ADR-854/856 文本，
        # ADR-859 扩字体/快照/文件夹同拖放口径）。直给
        # 按类封顶明说，文件夹展开封顶在分类单点。
        kind, problem = _open_arg_kind(arg, classify_repo_url)
        if problem is not None:
            return _error(version, problem)
        cap = (
            MAX_OPEN_FOLDERS
            if kind == "folder"
            else MAX_OPEN_ARCHIVES
            if kind
            in (
                "archive",
                "epub",
                "office",
                "richtext",
                "pdf",
                "subtitle",
                "lyrics",
                "table",
                "mail",
                "fb2",
                "webarchive",
                "notebook",
                "outline",
                "gettext",
                "bibliography",
                "calendarcard",
                "markup",
                "screenplay",
                "midi",
                "ofd",
                "mobi",
                "xliff",
                "feed",
                "enex",
                "xps",
                "anki",
                "legacyoffice",
                "msg",
                "visio",
                "diagram",
                "dxf",
                "geo",
                "playlist",
                "score",
                "localization",
                "postscript",
                "audio",
                "video",
                "image",
                "model",
                "design",
                "board",
                "database",
                "structured",
                "platform",
                "package",
                "iso",
                "cab",
                "xar",
                "sevenzip",
                "arcpio",
                "mdict",
                "stardict",
                "dsl",
                "dictd",
                "xdxf",
                "tbx",
                "tei",
                "dita",
                "jats",
                "docbook",
                "abiword",
                "graphml",
                "gedcom",
                "geojson",
                "osm",
                "gml",
                "dbf",
                "tcx",
                "hwpx",
                "scribus",
                "krita",
                "kicad",
                "freecad",
                "gimp",
                "idml",
                "illustrator",
                "mmap",
                "smmx",
                "cxl",
                "gexf",
                "xgmml",
                "tgf",
                "gv",
                "pajek",
                "sif",
                "leda",
                "tulip",
                "gdf",
                "dl",
                "puml",
                "mmd",
                "d2",
                "bpmn",
                "dmn",
                "cmmn",
                "archimate",
                "xmi",
                "ecore",
                "owl",
                "ttl",
                "jsonld",
                "nt",
                "trig",
                "sparql",
                "graphql",
                "proto",
                "thrift",
                "capnp",
                "fbs",
                "avro",
                "xsd",
                "rng",
                "sch",
                "dtd",
                "rnc",
                "yang",
                "asn1",
                "wsdl",
                "xslt",
                "xproc",
                "xquery",
                "scxml",
                "vxml",
                "grxml",
                "ssml",
                "emma",
                "smil",
                "mathml",
                "inkml",
                "n3",
                "rif",
                "ofn",
                "obo",
                "shex",
                "omn",
                "owx",
                "clp",
                "drl",
                "prolog",
                "mzn",
                "lp",
                "smt2",
                "tptp",
                "tla",
                "als",
                "pml",
                "smv",
                "prism",
                "mcrl2",
                "csp",
                "lean",
                "coq",
                "isabelle",
                "agda",
                "idris",
                "dafny",
                "fstar",
                "ats",
                "pvs",
                "bpl",
                "vpr",
                "mlw",
                "maude",
                "k",
                "bmachine",
                "vdmsl",
                "lustre",
                "xta",
                "pnml",
                "eventb",
                "spthy",
                "pv",
                "ec",
                "spdl",
                "hlpsl",
                "vp",
                "anb",
                "cv",
                "p",
                "dve",
                "ttcn3",
                "strl",
                "sdl",
                "msc",
                "vdmpp",
                "lotos",
                "cafeobj",
                "casl",
                "rsl",
                "aadl",
                "sysml",
                "g4",
                "abnf",
                "ebnf",
                "bnf",
                "peg",
                "lark",
                "pest",
                "nearley",
                "peggy",
                "ohm",
                "langium",
                "xtext",
                "textx",
                "javacc",
                "cup",
                "jflex",
                "bison",
                "flex",
                "re2c",
                "ragel",
                "gperf",
                "menhir",
                "ocamllex",
                "jison",
                "atg",
                "sablecc",
                "lalrpop",
                "bnfc",
                "sdf3",
                "rascal",
                "alex",
                "jjtree",
                "lezer",
                "lemon",
                "pegen",
                "marpa",
                "pegex",
                "treetop",
                "citrus",
                "jsgf",
                "fsg",
                "arpa",
                "mlf",
                "ctm",
                "stm",
                "rttm",
                "uem",
                "trn",
                "textgrid",
                "eaf",
                "exb",
                "cha",
                "trs",
                "anvil",
                "lab",
                "timit",
                "flextext",
                "lift",
                "sfm",
                "conllu",
                "brat",
                "naf",
                "folia",
                "gate",
                "tcf",
                "conll",
                "mrg",
                "conllx",
                "conll09",
                "iob",
                "bioes",
                "conllup",
                "conll03",
                "conll12",
                "penman",
                "sdp",
                "bio",
                "bmes",
                "conll02",
                "m2",
                "a1a2",
                "pubtator",
                "fasta",
                "fastq",
                "sam",
                "gff3",
                "bed",
                "gtf",
                "genbank",
                "embl",
                "gfa",
                "pdb",
                "xyz",
                "mol",
                "mol2",
                "cif",
                "gro",
                "psf",
                "prmtop",
                "top",
                "inpcrd",
                "lammps",
                "poscar",
                "xsf",
                "cell",
                "param",
                "fdf",
            )
            else MAX_OPEN_REPOS
            if kind == "repo"
            else IMPORT_KIND_CAPS[kind]
        )
        if kind_counts.get(kind, 0) >= cap:
            label = (
                "文件夹"
                if kind == "folder"
                else "压缩包"
                if kind == "archive"
                else "电子书"
                if kind == "epub"
                else "办公文档"
                if kind == "office"
                else "富文本文件"
                if kind == "richtext"
                else "PDF 文件"
                if kind == "pdf"
                else "字幕文件"
                if kind == "subtitle"
                else "歌词文件"
                if kind == "lyrics"
                else "表格文件"
                if kind == "table"
                else "邮件文件"
                if kind == "mail"
                else "FictionBook 电子书"
                if kind == "fb2"
                else "网页存档"
                if kind == "webarchive"
                else "笔记本"
                if kind == "notebook"
                else "大纲/思维导图文件"
                if kind == "outline"
                else "翻译文件"
                if kind == "gettext"
                else "文献库文件"
                if kind == "bibliography"
                else "日历/名片文件"
                if kind == "calendarcard"
                else "标记文本文件"
                if kind == "markup"
                else "剧本文件"
                if kind == "screenplay"
                else "MIDI 文件"
                if kind == "midi"
                else "OFD 文档"
                if kind == "ofd"
                else "MOBI 电子书"
                if kind == "mobi"
                else "XLIFF/TMX 翻译文件"
                if kind == "xliff"
                else "订阅源文件"
                if kind == "feed"
                else "笔记导出文件"
                if kind == "enex"
                else "XPS 文档"
                if kind == "xps"
                else "Anki 卡组"
                if kind == "anki"
                else "旧版办公文档"
                if kind == "legacyoffice"
                else "Outlook 邮件"
                if kind == "msg"
                else "Visio 绘图"
                if kind == "visio"
                else "图表"
                if kind == "diagram"
                else "CAD 图纸"
                if kind == "dxf"
                else "地理标注文件"
                if kind == "geo"
                else "播放列表文件"
                if kind == "playlist"
                else "乐谱文件"
                if kind == "score"
                else "本地化翻译文件"
                if kind == "localization"
                else "PostScript 文件"
                if kind == "postscript"
                else "音频文件"
                if kind == "audio"
                else "视频文件"
                if kind == "video"
                else "图片文件"
                if kind == "image"
                else "3D 模型文件"
                if kind == "model"
                else "设计稿文件"
                if kind == "design"
                else "白板文件"
                if kind == "board"
                else "数据库文件"
                if kind == "database"
                else "结构化数据文件"
                if kind == "structured"
                else "平台条目文件"
                if kind == "platform"
                else "系统安装包"
                if kind == "package"
                else "ISO 镜像"
                if kind == "iso"
                else "Cabinet 包"
                if kind == "cab"
                else "XAR 包"
                if kind == "xar"
                else "7z 包"
                if kind == "sevenzip"
                else "ar/cpio 归档"
                if kind == "arcpio"
                else "MDict 词典"
                if kind == "mdict"
                else "StarDict 词典"
                if kind == "stardict"
                else "DSL 词典"
                if kind == "dsl"
                else "dictd 词典"
                if kind == "dictd"
                else "XDXF 词典"
                if kind == "xdxf"
                else "TBX 术语库"
                if kind == "tbx"
                else "TEI 学术文本"
                if kind == "tei"
                else "DITA 技术文档"
                if kind == "dita"
                else "JATS 期刊论文"
                if kind == "jats"
                else "DocBook 文档"
                if kind == "docbook"
                else "AbiWord 文档"
                if kind == "abiword"
                else "GraphML 图"
                if kind == "graphml"
                else "GEDCOM 家谱"
                if kind == "gedcom"
                else "GeoJSON 地理数据"
                if kind == "geojson"
                else "OSM 地图数据"
                if kind == "osm"
                else "GML 地理标记"
                if kind == "gml"
                else "DBF 属性表"
                if kind == "dbf"
                else "TCX 运动记录"
                if kind == "tcx"
                else "HWPX 文档"
                if kind == "hwpx"
                else "Scribus 文档"
                if kind == "scribus"
                else "Krita 文档"
                if kind == "krita"
                else "KiCad 设计文件"
                if kind == "kicad"
                else "FreeCAD 文档"
                if kind == "freecad"
                else "GIMP 文档"
                if kind == "gimp"
                else "InDesign IDML 文档"
                if kind == "idml"
                else "Illustrator 文档"
                if kind == "illustrator"
                else "MindManager 导图"
                if kind == "mmap"
                else "SimpleMind 导图"
                if kind == "smmx"
                else "CmapTools 概念图"
                if kind == "cxl"
                else "GEXF 图"
                if kind == "gexf"
                else "XGMML 图"
                if kind == "xgmml"
                else "TGF 图"
                if kind == "tgf"
                else "Graphviz 图"
                if kind == "gv"
                else "Pajek 图"
                if kind == "pajek"
                else "SIF 图"
                if kind == "sif"
                else "LEDA 图"
                if kind == "leda"
                else "Tulip 图"
                if kind == "tulip"
                else "GUESS 图"
                if kind == "gdf"
                else "UCINET DL 图"
                if kind == "dl"
                else "PlantUML 图"
                if kind == "puml"
                else "Mermaid 图"
                if kind == "mmd"
                else "D2 图"
                if kind == "d2"
                else "BPMN 图"
                if kind == "bpmn"
                else "DMN 决策模型"
                if kind == "dmn"
                else "CMMN 案例模型"
                if kind == "cmmn"
                else "ArchiMate 架构模型"
                if kind == "archimate"
                else "UML XMI 模型"
                if kind == "xmi"
                else "EMF Ecore 元模型"
                if kind == "ecore"
                else "OWL 本体"
                if kind == "owl"
                else "Turtle RDF"
                if kind == "ttl"
                else "JSON-LD"
                if kind == "jsonld"
                else "N-Triples/N-Quads"
                if kind == "nt"
                else "TriG"
                if kind == "trig"
                else "SPARQL"
                if kind == "sparql"
                else "GraphQL"
                if kind == "graphql"
                else "Protobuf"
                if kind == "proto"
                else "Thrift"
                if kind == "thrift"
                else "Cap'n Proto"
                if kind == "capnp"
                else "FlatBuffers"
                if kind == "fbs"
                else "Avro"
                if kind == "avro"
                else "XML Schema"
                if kind == "xsd"
                else "RELAX NG"
                if kind == "rng"
                else "Schematron"
                if kind == "sch"
                else "DTD"
                if kind == "dtd"
                else "RELAX NG 紧凑语法"
                if kind == "rnc"
                else "YANG"
                if kind == "yang"
                else "ASN.1"
                if kind == "asn1"
                else "WSDL"
                if kind == "wsdl"
                else "XSLT"
                if kind == "xslt"
                else "XProc"
                if kind == "xproc"
                else "XQuery"
                if kind == "xquery"
                else "SCXML"
                if kind == "scxml"
                else "VoiceXML"
                if kind == "vxml"
                else "SRGS 语法"
                if kind == "grxml"
                else "SSML 语音合成"
                if kind == "ssml"
                else "EMMA 多模态标注"
                if kind == "emma"
                else "SMIL 多媒体演示"
                if kind == "smil"
                else "MathML 数学公式"
                if kind == "mathml"
                else "InkML 数字墨迹"
                if kind == "inkml"
                else "Notation3 规则"
                if kind == "n3"
                else "RIF 规则"
                if kind == "rif"
                else "OWL 本体"
                if kind == "ofn"
                else "OBO 本体"
                if kind == "obo"
                else "ShEx 形状"
                if kind == "shex"
                else "Manchester 本体"
                if kind == "omn"
                else "OWL/XML 本体"
                if kind == "owx"
                else "CLIPS 规则"
                if kind == "clp"
                else "Drools 规则"
                if kind == "drl"
                else "Prolog 规则"
                if kind == "prolog"
                else "MiniZinc 约束模型"
                if kind == "mzn"
                else "ASP 回答集程序"
                if kind == "lp"
                else "SMT-LIB 约束问题"
                if kind == "smt2"
                else "TPTP 定理证明问题"
                if kind == "tptp"
                else "TLA+ 规约"
                if kind == "tla"
                else "Alloy 规约"
                if kind == "als"
                else "Promela 规约"
                if kind == "pml"
                else "NuSMV 模型"
                if kind == "smv"
                else "PRISM 模型"
                if kind == "prism"
                else "mCRL2 规约"
                if kind == "mcrl2"
                else "CSP 规约"
                if kind == "csp"
                else "Lean 证明"
                if kind == "lean"
                else "Coq 证明"
                if kind == "coq"
                else "Isabelle 证明"
                if kind == "isabelle"
                else "Agda 证明"
                if kind == "agda"
                else "Idris 程序"
                if kind == "idris"
                else "Dafny 程序"
                if kind == "dafny"
                else "F* 程序"
                if kind == "fstar"
                else "ATS 程序"
                if kind == "ats"
                else "PVS 理论"
                if kind == "pvs"
                else "Boogie 程序"
                if kind == "bpl"
                else "Viper 程序"
                if kind == "vpr"
                else "Why3 程序"
                if kind == "mlw"
                else "Maude 规约"
                if kind == "maude"
                else "K 规约"
                if kind == "k"
                else "B 机器"
                if kind == "bmachine"
                else "VDM-SL 规约"
                if kind == "vdmsl"
                else "Lustre 程序"
                if kind == "lustre"
                else "UPPAAL 模型"
                if kind == "xta"
                else "Petri 网"
                if kind == "pnml"
                else "Event-B"
                if kind == "eventb"
                else "Tamarin"
                if kind == "spthy"
                else "ProVerif"
                if kind == "pv"
                else "EasyCrypt"
                if kind == "ec"
                else "Scyther"
                if kind == "spdl"
                else "AVISPA"
                if kind == "hlpsl"
                else "Verifpal"
                if kind == "vp"
                else "Alice & Bob"
                if kind == "anb"
                else "CryptoVerif"
                if kind == "cv"
                else "P语言"
                if kind == "p"
                else "DiVinE"
                if kind == "dve"
                else "TTCN-3"
                if kind == "ttcn3"
                else "Esterel"
                if kind == "strl"
                else "SDL"
                if kind == "sdl"
                else "MSC"
                if kind == "msc"
                else "VDM++"
                if kind == "vdmpp"
                else "LOTOS"
                if kind == "lotos"
                else "CafeOBJ"
                if kind == "cafeobj"
                else "CASL"
                if kind == "casl"
                else "RAISE"
                if kind == "rsl"
                else "AADL"
                if kind == "aadl"
                else "SysML"
                if kind == "sysml"
                else "ANTLR"
                if kind == "g4"
                else "ABNF"
                if kind == "abnf"
                else "EBNF"
                if kind == "ebnf"
                else "BNF"
                if kind == "bnf"
                else "PEG"
                if kind == "peg"
                else "Lark"
                if kind == "lark"
                else "Pest"
                if kind == "pest"
                else "Nearley"
                if kind == "nearley"
                else "Peggy"
                if kind == "peggy"
                else "Ohm"
                if kind == "ohm"
                else "Langium"
                if kind == "langium"
                else "Xtext"
                if kind == "xtext"
                else "textX"
                if kind == "textx"
                else "JavaCC"
                if kind == "javacc"
                else "CUP"
                if kind == "cup"
                else "JFlex"
                if kind == "jflex"
                else "Bison"
                if kind == "bison"
                else "Flex"
                if kind == "flex"
                else "re2c"
                if kind == "re2c"
                else "Ragel"
                if kind == "ragel"
                else "gperf"
                if kind == "gperf"
                else "Menhir"
                if kind == "menhir"
                else "ocamllex"
                if kind == "ocamllex"
                else "Jison"
                if kind == "jison"
                else "Coco/R"
                if kind == "atg"
                else "SableCC"
                if kind == "sablecc"
                else "LALRPOP"
                if kind == "lalrpop"
                else "BNFC"
                if kind == "bnfc"
                else "SDF3"
                if kind == "sdf3"
                else "Rascal"
                if kind == "rascal"
                else "Alex"
                if kind == "alex"
                else "JJTree"
                if kind == "jjtree"
                else "Lezer"
                if kind == "lezer"
                else "Lemon"
                if kind == "lemon"
                else "Pegen"
                if kind == "pegen"
                else "Marpa"
                if kind == "marpa"
                else "Pegex"
                if kind == "pegex"
                else "Treetop"
                if kind == "treetop"
                else "Citrus"
                if kind == "citrus"
                else "JSGF"
                if kind == "jsgf"
                else "FSG"
                if kind == "fsg"
                else "ARPA"
                if kind == "arpa"
                else "MLF"
                if kind == "mlf"
                else "CTM"
                if kind == "ctm"
                else "STM"
                if kind == "stm"
                else "RTTM"
                if kind == "rttm"
                else "UEM"
                if kind == "uem"
                else "TRN"
                if kind == "trn"
                else "TextGrid"
                if kind == "textgrid"
                else "EAF"
                if kind == "eaf"
                else "EXB"
                if kind == "exb"
                else "CHA"
                if kind == "cha"
                else "TRS"
                if kind == "trs"
                else "ANVIL"
                if kind == "anvil"
                else "HTK 标签"
                if kind == "lab"
                else "TIMIT 对齐"
                if kind == "timit"
                else "FLExText"
                if kind == "flextext"
                else "LIFT"
                if kind == "lift"
                else "SFM"
                if kind == "sfm"
                else "CoNLL-U"
                if kind == "conllu"
                else "brat"
                if kind == "brat"
                else "NAF"
                if kind == "naf"
                else "FoLiA"
                if kind == "folia"
                else "GATE"
                if kind == "gate"
                else "TCF"
                if kind == "tcf"
                else "CoNLL"
                if kind == "conll"
                else "MRG"
                if kind == "mrg"
                else "CoNLL-X"
                if kind == "conllx"
                else "CoNLL-2009"
                if kind == "conll09"
                else "IOB"
                if kind == "iob"
                else "BIOES/BILOU"
                if kind == "bioes"
                else "CoNLL-U Plus"
                if kind == "conllup"
                else "CoNLL-2003"
                if kind == "conll03"
                else "CoNLL-2012"
                if kind == "conll12"
                else "PENMAN"
                if kind == "penman"
                else "SDP"
                if kind == "sdp"
                else "BIO"
                if kind == "bio"
                else "BMES"
                if kind == "bmes"
                else "CoNLL-2002"
                if kind == "conll02"
                else "M2"
                if kind == "m2"
                else "A1/A2"
                if kind == "a1a2"
                else "PubTator"
                if kind == "pubtator"
                else "FASTA"
                if kind == "fasta"
                else "FASTQ"
                if kind == "fastq"
                else "SAM"
                if kind == "sam"
                else "GFF3"
                if kind == "gff3"
                else "BED"
                if kind == "bed"
                else "GTF"
                if kind == "gtf"
                else "GenBank"
                if kind == "genbank"
                else "EMBL"
                if kind == "embl"
                else "GFA"
                if kind == "gfa"
                else "PDB"
                if kind == "pdb"
                else "XYZ"
                if kind == "xyz"
                else "MOL/SDF"
                if kind == "mol"
                else "MOL2"
                if kind == "mol2"
                else "CIF"
                if kind == "cif"
                else "GRO"
                if kind == "gro"
                else "PSF"
                if kind == "psf"
                else "PRMTOP"
                if kind == "prmtop"
                else "TOP"
                if kind == "top"
                else "INPCRD"
                if kind == "inpcrd"
                else "LAMMPS"
                if kind == "lammps"
                else "POSCAR"
                if kind == "poscar"
                else "XSF"
                if kind == "xsf"
                else "CELL"
                if kind == "cell"
                else "PARAM"
                if kind == "param"
                else "FDF"
                if kind == "fdf"
                else _KIND_LABELS[kind]
            )
            return _error(
                version,
                f"一次至多打开 {cap} 个{label}，多余的参数: {_echo(arg)}",
            )
        kind_counts[kind] = kind_counts.get(kind, 0) + 1
        open_files.append(arg)
        index += 1
    return CliDecision(
        exit_code=None,
        open_file=open_files[0] if open_files else None,
        open_files=tuple(open_files),
    )


def _oversized_geometry(value: str) -> bool:
    """几何值是否超限：Qt 忽略的形态（解析不了）放行。"""
    match = _GEOMETRY_RE.fullmatch(value)
    if match is None:
        return False
    width = int(match.group(1))
    height = int(match.group(2))
    return (
        width > _MAX_WINDOW_DIMENSION
        or height > _MAX_WINDOW_DIMENSION
        or width * height > _MAX_WINDOW_AREA
    )


def sanitize_qt_args(
    args: list[str],
    environ: Mapping[str, str] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """剔除超限的 -qwindowgeometry，返回（参数, 警告）。

    只动实证咬人的巨值窗口几何（ADR-764）；其余参数
    （含其他 Qt 开关与其值）逐字不动、顺序不变。
    多次出现时 Qt 取最后一次，超限的每一对都剔除，
    合法的前一次自然生效。
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_QT_ARGS") == "1":
        return tuple(args), ()
    cleaned: list[str] = []
    warnings: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--":
            cleaned.extend(args[index:])
            break
        if arg.startswith("-") and arg != "-":
            name, eq, _value = arg.lstrip("-").partition("=")
            if name in _QT_VALUE_OPTIONS and not eq and index + 1 < len(args):
                value = args[index + 1]
                if name == "qwindowgeometry" and _oversized_geometry(value):
                    warnings.append(
                        f"警告: -qwindowgeometry {_echo(value)} 的窗口尺寸"
                        "过大（单边须不超过 32768、面积须不超过 "
                        "16384x8192，过大时界面画不出来甚至退出信号"
                        "无反应），已忽略并按默认窗口尺寸启动；"
                        "确需原样保留可设置 TYPETYPE_KEEP_QT_ARGS=1。\n"
                    )
                else:
                    cleaned.extend((arg, value))
                index += 2
                continue
        cleaned.append(arg)
        index += 1
    return tuple(cleaned), tuple(warnings)
