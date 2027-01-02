"""QML 通信适配层。

仅负责：
- 属性代理（QML 属性绑定透传到各个 Adapter）
- 信号转发（Adapter 信号 -> Bridge 信号 -> QML）
- Slot 入口（QML 调用 -> Bridge 调用 -> Adapter）
- 全局键盘监听器持有与转发（Wayland 平台特殊处理）
"""

from __future__ import annotations

import copy
import json
import math
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtQuick import QQuickTextDocument

from ..ott_sdk.normalize import classify_repo_subscription_url
from ..ports.key_codes import KeyCodes
from ..utils.file_read import ensure_regular_file, open_regular_file
from ..utils.import_expand import (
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
    XSD_SUFFIXES,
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
    IMPORT_KIND_SUFFIXES,
    single_compressed_kind,
)
from ..utils.import_expand import file_url_to_path
from ..utils.import_expand import classify_import_urls as _classify_import_urls_core
from ..utils.logger import log_info, log_warning
from ..utils.safe_json import bounded_json_loads
from ..utils.safe_numbers import (
    MAX_QT_INT,
    clamp_integral,
    clamp_metric,
    clean_bounded_text,
    clean_cursor_position,
    clean_identity_text,
    clean_text_id,
    is_finite_number,
    is_valid_identity_text,
)
from ..utils.slice_criteria import infer_condition_on
from ..utils.slice_snapshot import (
    clean_pending_slice_params,
    sanitize_advance_mode,
    sanitize_progress_entry,
    sanitize_shuffle_seed,
)
from ..utils.text_normalize import prepare_typing_text, shuffle_text_clusters
from ..application.exception_handler import GlobalExceptionHandler
from ..application.usecases.slice_progress_usecase import (
    compute_progress_key as _compute_progress_key,
)


if TYPE_CHECKING:
    from ..ports.key_listener import KeyListener
    from ..ports.ott_segment_provider_factory import OttSegmentProviderFactory
    from ..ports.text_segment_provider import TextSegmentProvider
    from ..application.gateways.typing_totals_gateway import TypingTotalsGateway
    from ..application.gateways.typing_history_gateway import TypingHistoryGateway
    from ..application.usecases.slice_metrics_prefs_usecase import (
        SliceMetricsPrefsUseCase,
    )
    from ..application.usecases.slice_progress_usecase import SliceProgressUseCase
    from .adapters.char_stats_adapter import CharStatsAdapter
    from .adapters.local_article_adapter import LocalArticleAdapter
    from .adapters.registry_adapter import RegistryAdapter
    from .adapters.text_adapter import TextAdapter
    from .adapters.trainer_adapter import TrainerAdapter
    from .adapters.typing_adapter import TypingAdapter
    from .adapters.upload_text_adapter import UploadTextAdapter
    from .adapters.wenlai_adapter import WenlaiAdapter
    from .adapters.ai_text_adapter import AiTextAdapter
    from .adapters.font_adapter import FontAdapter
    from .adapters.update_adapter import UpdateAdapter
    from .adapters.ziti_adapter import ZitiAdapter

from .models.open_library_model import ExpandedStateStore, OpenLibraryListModel
from .text_load_coordinator import TextLoadCoordinator, TextSessionRequest


# ADR-718：Bridge 先做副作用（清状态/建请求/切字体）再转发
# Adapter 的入口，参数先在本层校验（与 Adapter 同口径），毒化
# 不清状态、不建请求；其余纯转发入口由 Adapter 收口。
# ADR-722：Bridge 自有 Slot/Property 直达面同口径收口——身份
# 整串拒绝不截断、展示截断 512、bool 只认真 bool、计数钳
# MAX_QT_INT、校验在清状态/派发/落盘之前、失败不写状态、
# 回包非 dict/list 不冒充、getter 深拷贝断别名。
_MAX_IDENTITY_CHARS = 512
_MAX_URL_CHARS = 4096
_MAX_TITLE_CHARS = 512
_ON_FAIL_ACTIONS = frozenset({"retype", "none", "shuffle"})


def _valid_segment_args(item_id: object, index: object, size: object) -> bool:
    return (
        isinstance(item_id, str)
        and bool(item_id)
        and "\x00" not in item_id
        and clean_identity_text(item_id, 512) == item_id
        and isinstance(index, int)
        and not isinstance(index, bool)
        and 1 <= index <= MAX_QT_INT
        and isinstance(size, int)
        and not isinstance(size, bool)
        and 1 <= size <= MAX_QT_INT
    )


def _integral_value(value: object) -> int | None:
    """真 int / 整数值 float → int；bool/字符串/非整数/非有限 → None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


def _positive_int(value: object) -> int | None:
    """正整数量：非法/≤0 回 None（拒绝），巨数钳 MAX_QT_INT。"""
    number = _integral_value(value)
    if number is None or number < 1:
        return None
    return min(number, MAX_QT_INT)


def _nonnegative_int(value: object) -> int | None:
    """非负整数量：非法/负数回 None（拒绝），巨数钳 MAX_QT_INT。"""
    number = _integral_value(value)
    if number is None or number < 0:
        return None
    return min(number, MAX_QT_INT)


def _clean_bool(value: object) -> bool:
    """bool 只认真 True（"false"/容器/1 不冒充）。"""
    return value is True


def _clean_int(
    value: object, low: int = 0, high: int = MAX_QT_INT, default: int = 0
) -> int:
    return clamp_integral(value, low, high, default)


def _clean_float(value: object) -> float:
    """非负有限指标：NaN/inf/字符串/容器回 0，不进 Property。"""
    if not is_finite_number(value):
        return 0.0
    return max(0.0, clamp_metric(value))


def _deep_copy_dict(value: object) -> dict:
    """回包 dict 深拷贝断别名；非 dict 不冒充，回空 dict。"""
    if not isinstance(value, dict):
        return {}
    try:
        return copy.deepcopy(value)
    except Exception:
        return {}


def _deep_copy_list(value: object) -> list:
    """回包 list 深拷贝断别名；非 list 不冒充，回空 list。"""
    if not isinstance(value, list):
        return []
    try:
        return copy.deepcopy(value)
    except Exception:
        return []


def _clean_json_value(
    value: object, *, truncate_strings: int | None = None, _depth: int = 0
) -> Any:
    """JSON 形状清洗：非有限 float 回 0、巨数钳界、非 str 键丢弃。

    正文类字符串不截断（truncate_strings=None）；展示行
    （历史记录）传 512。未知类型回 None，不冒充。
    """
    if _depth > 20:
        return None
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return clamp_integral(value, -(10**15), 10**15, 0)
    if isinstance(value, float):
        return clamp_metric(value) if math.isfinite(value) else 0.0
    if isinstance(value, str):
        if truncate_strings is not None:
            return value[:truncate_strings]
        return value
    if isinstance(value, dict):
        return {
            key: _clean_json_value(
                item, truncate_strings=truncate_strings, _depth=_depth + 1
            )
            for key, item in value.items()
            if isinstance(key, str)
        }
    if isinstance(value, (list, tuple)):
        return [
            _clean_json_value(
                item, truncate_strings=truncate_strings, _depth=_depth + 1
            )
            for item in value[:10000]
        ]
    return None


def _clean_history_rows(value: object) -> list:
    """历史记录/趋势回包：只认 list of dict，数值/文本清洗后回拷贝。"""
    if not isinstance(value, list):
        return []
    rows = []
    for row in value[:10000]:
        if isinstance(row, dict):
            rows.append(_clean_json_value(row, truncate_strings=_MAX_TITLE_CHARS))
    return rows


def _clean_device_rows(value: object) -> list[dict]:
    """设备行清洗：path 身份整串拒绝、name/type 展示截断、bool 只认真。

    返回全新 dict 列表，与缓存断别名；毒化行丢弃不裸崩。
    """
    if not isinstance(value, (list, tuple)):
        return []
    rows: list[dict] = []
    for row in value[:1000]:
        if not isinstance(row, dict):
            continue
        path = row.get("path")
        if not is_valid_identity_text(path, _MAX_IDENTITY_CHARS):
            continue
        rows.append(
            {
                "path": path,
                "name": clean_bounded_text(row.get("name"), _MAX_TITLE_CHARS),
                "type": clean_bounded_text(row.get("type"), _MAX_TITLE_CHARS)
                or "unknown",
                "is_keyboard": row.get("is_keyboard") is True,
            }
        )
    return rows


def _segment_result_parts(result: object) -> tuple[str, int, int] | None:
    """SegmentResult 回包形状守卫：content 只认 str、片号钳 Qt 界。"""
    content = getattr(result, "content", None)
    index = _positive_int(getattr(result, "index", None))
    total = _positive_int(getattr(result, "total", None))
    if not isinstance(content, str) or index is None or total is None:
        return None
    return content, index, total


class _FederationSegmentAdapter:
    """把 OttFederationProvider 适配成 OttSegmentProvider 所需的接口。

    OttSegmentProvider 通过 ``fetch_ott_segment(entry_id, revision_id, index, size)``
    获取分段内容；本适配器将调用转发到
    ``federation.get_segment(authority, entry_id, revision_id, index, size)``。
    """

    def __init__(self, federation, authority: str) -> None:
        self._federation = federation
        self.authority = authority

    def fetch_ott_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        source_segment_size: int = 1000,
    ) -> dict | None:
        # ADR-722：参数先校验再派发，毒化回既有失败形状（None），
        # 容器不 str() 冒充身份、回包非 dict 不裸崩。
        index = _positive_int(segment_index)
        size = _positive_int(source_segment_size)
        if (
            not is_valid_identity_text(self.authority, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(entry_id, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(revision_id, 128)
            or index is None
            or size is None
        ):
            return None
        data = self._federation.get_segment(
            self.authority,
            entry_id,
            revision_id,
            index,
            size,
        )
        if not isinstance(data, dict):
            return None
        content = data.get("content", "")
        if not isinstance(content, str):
            return None
        result_entry = data.get("entry_id", entry_id)
        result_revision = data.get("revision_id", revision_id)
        content_hash = data.get("content_hash", "")
        return {
            "entry_id": (
                result_entry
                if is_valid_identity_text(result_entry, _MAX_IDENTITY_CHARS)
                else entry_id
            ),
            "revision_id": (
                result_revision
                if is_valid_identity_text(result_revision, 128)
                else revision_id
            ),
            "index": clamp_integral(data.get("index", index), 1, MAX_QT_INT, index),
            "start_char": clamp_integral(data.get("start_char", 0), 0, MAX_QT_INT, 0),
            "end_char": clamp_integral(
                data.get("end_char", len(content)),
                0,
                MAX_QT_INT,
                min(len(content), MAX_QT_INT),
            ),
            "char_count": clamp_integral(
                data.get("char_count", len(content)),
                0,
                MAX_QT_INT,
                min(len(content), MAX_QT_INT),
            ),
            "content_hash": (
                content_hash
                if is_valid_identity_text(content_hash, _MAX_IDENTITY_CHARS)
                else ""
            ),
            "content": content,
        }


class Bridge(QObject):
    """QML 通信适配层。"""

    # 信号定义
    typeSpeedChanged = Signal()
    keyStrokeChanged = Signal()
    codeLengthChanged = Signal()
    charNumChanged = Signal()
    totalTimeChanged = Signal()
    readOnlyChanged = Signal()
    historyRecordUpdated = Signal(dict)
    typingEnded = Signal()
    textLoaded = Signal(str, int, str)  # (text_content, text_id, source_label)
    textLoadFailed = Signal(str)
    cursorPosChanged = Signal(int)
    specialPlatformConfirmed = Signal(bool)
    keyAccuracyChanged = Signal()
    typingPausedChanged = Signal()
    weakestCharsLoaded = Signal(list)
    weakestCharsLoadFailed = Signal(str)  # ADR-629：薄弱字查询失败转发
    weakPracticeGenerated = Signal(dict)
    weakPracticeFailed = Signal(str)
    charStatsSyncExported = Signal(dict)
    charStatsSyncImported = Signal(dict)
    # ADR-860：多快照批量预览/合并逐份结果（适配层同名
    # 信号转发）；设置页逐行承接、MainDropImport 等它
    # 推进分组队列。
    charStatsSyncBatchImported = Signal(dict)
    # ADR-845：拖放快照预览已派发——设置页据此置导入卡 busy
    # （按钮路径的 busy 由点击置，拖放路径无点击）。
    charStatsSyncDropPreviewStarted = Signal()
    # ADR-852：Ctrl+V 粘贴的是字体/快照文件——成败承接面在
    # 设置页，桥接只发 (kind, urls)，MainPasteImport 按拖放
    # 同路 push 设置页再调 loadDropped*。ADR-853 起 kind
    # 另有 "repo"（粘贴的是仓库订阅地址，urls 只含规范形
    # 一条），MainPasteImport 转 routeRepo 进添加订阅。
    clipboardImportRequested = Signal(str, list)
    # ADR-853：拖入/粘贴仓库链接路由已到载文页——添加订阅
    # 对话框据此预填规范形地址并自动预览（不自动订阅，
    # 确认与信任门仍归用户）。
    openAddRepoRequested = Signal(str)
    # ADR-854/856：命令行/转发文本文件参数——bootstrap
    # 在主窗口加载后发 file:// 地址列表，MainDropImport
    # 按拖放同路进导入队列逐个 push 导入文本页填预览
    # （确认归用户，不直接载入）。
    openTextFilesRequested = Signal(list)
    # ADR-859：命令行/转发导入分组（文本/字体/快照/
    # 文件夹展开）——[{kind, urls}]，MainDropImport
    # routeGroups 按拖放同路逐组分发。
    openImportGroupsRequested = Signal(list)
    # ADR-856：导入页取消当前预览——MainDropImport 据此
    # 把导入队列推进到下一个文件（无队列时无动作）。
    importPreviewCancelled = Signal()
    charStatsSyncExportFailed = Signal(str)
    charStatsSyncImportFailed = Signal(str)
    charStatsSyncRestoreFailed = Signal(str)
    charStatsSyncRestorePreviewed = Signal(dict)
    charStatsSyncRestored = Signal(dict)
    charStatsReportLoaded = Signal(dict)
    charStatsReportFailed = Signal(str)
    charStatsReportExported = Signal(dict)
    charStatsReportExportFailed = Signal(str)
    charStatsDailyTrendLoaded = Signal(dict)
    charStatsDailyTrendFailed = Signal(str)
    charStatsDailyRankingLoaded = Signal(dict)
    charStatsDailyRankingFailed = Signal(str)
    charStatsDailyTrendExported = Signal(dict)
    charStatsDailyTrendExportFailed = Signal(str)
    charStatsDailyRankingExported = Signal(dict)
    charStatsDailyRankingExportFailed = Signal(str)
    charStatsDailyDetailExported = Signal(dict)
    charStatsDailyDetailExportFailed = Signal(str)
    charStatsDailyDetailImportPreviewed = Signal(dict)
    charStatsDailyDetailImported = Signal(dict)
    charStatsDailyDetailFailed = Signal(str)
    # 按日明细恢复（Phase 21-part1，见 ADR-184）：Adapter
    # restorePreviewed / restored / restoreFailed 的同名转发。
    charStatsDailyDetailRestorePreviewed = Signal(dict)
    charStatsDailyDetailRestored = Signal(dict)
    charStatsDailyDetailRestoreFailed = Signal(str)
    # 按日明细删除（Phase 24-part2，见 ADR-191）：Adapter
    # deletePreviewed / deleted / deleteFailed 的同名转发。
    charStatsDailyDetailDeletePreviewed = Signal(dict)
    charStatsDailyDetailDeleted = Signal(dict)
    charStatsDailyDetailDeleteFailed = Signal(str)
    # 按日明细区间汇总（Phase 25-part2，见 ADR-194）：Adapter
    # dailyRangeSummaryLoaded / dailyRangeSummaryFailed 的同名转发。
    charStatsDailyRangeSummaryLoaded = Signal(dict)
    charStatsDailyRangeSummaryFailed = Signal(str)
    # 按日明细区间汇总导出（Phase 26-part1，见 ADR-196）：Adapter
    # dailyRangeSummaryExported / ExportFailed 的同名转发。
    charStatsDailyRangeSummaryExported = Signal(dict)
    charStatsDailyRangeSummaryExportFailed = Signal(str)
    # 按日明细区间单字榜单（Phase 27-part2，见 ADR-199）：Adapter
    # dailyRangeRankingLoaded / Failed 与 exported / ExportFailed
    # 的同名转发。
    charStatsDailyRangeRankingLoaded = Signal(dict)
    charStatsDailyRangeRankingFailed = Signal(str)
    charStatsDailyRangeRankingExported = Signal(dict)
    charStatsDailyRangeRankingExportFailed = Signal(str)
    # 按日明细双区间对比（Phase 28-part2，见 ADR-202）：Adapter
    # dailyRangeComparisonLoaded / Failed 与 exported / ExportFailed
    # 的同名转发。
    charStatsDailyRangeComparisonLoaded = Signal(dict)
    charStatsDailyRangeComparisonFailed = Signal(str)
    charStatsDailyRangeComparisonExported = Signal(dict)
    charStatsDailyRangeComparisonExportFailed = Signal(str)
    # 按日明细单字历史轨迹（Phase 29-part2，见 ADR-205）：Adapter
    # dailyCharHistoryLoaded / Failed 与 exported / ExportFailed
    # 的同名转发。
    charStatsDailyCharHistoryLoaded = Signal(dict)
    charStatsDailyCharHistoryFailed = Signal(str)
    charStatsDailyCharHistoryExported = Signal(dict)
    charStatsDailyCharHistoryExportFailed = Signal(str)
    charStatsDailyDetailGuardedExported = Signal(dict)
    charStatsDailyDetailGuardBlocked = Signal(dict)
    charStatsDailyDetailGuardedExportFailed = Signal(str)
    charStatsDailyExportLedgerLoaded = Signal(dict)
    charStatsDailyExportLedgerFailed = Signal(str)
    charStatsDailyExportLedgerExported = Signal(dict)
    charStatsDailyExportLedgerExportFailed = Signal(str)
    charStatsDailyImportReceiptsLoaded = Signal(dict)
    charStatsDailyImportReceiptsFailed = Signal(str)
    charStatsDailyImportReceiptsExported = Signal(dict)
    charStatsDailyImportReceiptsExportFailed = Signal(str)
    uploadResult = Signal(bool, str, int)  # (success, message, server_text_id)
    textFileLoaded = Signal(str)  # 文件导入：预览内容
    textFilePathLoaded = Signal(str)  # 文件导入：文件路径（用于上传）
    textIdChanged = Signal()
    # 载文模式信号
    sliceModeChanged = Signal()
    sliceStatusChanged = Signal(str)
    # OTT Repo 联邦目录信号
    reposChanged = Signal(list)  # list of repo summary dicts
    reposLoadFailed = Signal(str)
    # 预览 manifest 摘要 dict。必须是 Signal(dict)：Signal(object) 的
    # dict 在 QML 侧读不到任何键（见 registry_adapter.py，ADR-436）。
    repoManifestPreviewed = Signal(dict)
    # HCI H1（ADR-425）：订阅物化失败（url, message），供发现页/目录直加行内展示。
    repoMaterializeFailed = Signal(str, str)
    # 注册表索引 payload（发现页只读展示）。必须是 Signal(dict)：
    # Signal(object) 的 dict 在 QML 侧不可读（ADR-436）。
    registryIndexLoaded = Signal(dict)  # 注册表索引 payload（发现页只读展示）
    registryIndexFailed = Signal(str)
    registryFederatedEntriesLoaded = Signal(list)  # list of entry dicts
    registryFederatedEntriesLoadFailed = Signal(str)
    registryFederatedEntriesLoadingChanged = Signal()
    refreshingFederatedSourceChanged = Signal()  # 源（authority）级刷新组头动画
    refreshingFederatedSourcesChanged = Signal()  # 并发源级刷新集合变化
    # (authority, status dict)：必须是 Signal(str, dict)——object 参数
    # 的 dict 在 QML 侧不可读（源详情 _status 与载文页失败判定，ADR-436）。
    federatedSourceStatusChanged = Signal(str, dict)  # (authority, status dict)
    sourceRefreshOverrideChangeFailed = Signal(str)  # ADR-637：刷新覆盖写失败
    # 会话状态机信号
    scriptsEnabledChanged = Signal()
    chordModeChanged = Signal()
    penalizedSpeedChanged = Signal()
    scoreTextConfigChanged = Signal()
    windowTitleChanged = Signal()
    textTitleChanged = Signal()
    defaultTextSourceKeyChanged = Signal()
    typingTotalsChanged = Signal()
    # 打字历史记录信号
    typingHistoryChanged = Signal()
    typingHistorySummaryChanged = Signal()
    # 晴发文信号
    wenlaiLoadFailed = Signal(str)
    wenlaiLoadingChanged = Signal()
    wenlaiLoginResult = Signal(bool, str)
    wenlaiLoginStateChanged = Signal()
    wenlaiConfigChanged = Signal()
    wenlaiSegmentLabelChanged = Signal()
    wenlaiDifficultiesLoaded = Signal(list)
    wenlaiCategoriesLoaded = Signal(list)
    wenlaiOptionsLoadFailed = Signal(str, str)  # ADR-633: (kind, message)
    # ADR-637：设置页写操作无适配器失败（先发配置/登录态变更回滚控件，
    # 再发本信号进错误行；ADR-635 字提示开关同款）。
    wenlaiSettingsChangeFailed = Signal(str)
    # AI 智能推荐信号
    aiTextPartial = Signal(str)  # 流式：当前已累积的全部文本
    aiTextFailed = Signal(str)
    aiTextLoadingChanged = Signal()
    aiConfigChanged = Signal()
    aiConfigChangeFailed = Signal(str)  # ADR-637：AI 配置写无适配器失败
    # 本地长文信号
    localArticlesLoaded = Signal(list)
    localArticlesLoadFailed = Signal(str)
    localArticleSegmentLoaded = Signal(dict)
    localArticleSegmentLoadFailed = Signal(str)
    localArticleLoadingChanged = Signal()
    localArticleDeleted = Signal(bool, str)
    localArticleRenamed = Signal(bool, str)
    localArticlePreviewLoaded = Signal(str)
    localArticlePreviewFailed = Signal(str)  # ADR-634
    # 字提示信号
    zitiSchemesLoaded = Signal(list)
    zitiSchemesLoadFailed = Signal(str)
    zitiSchemeLoaded = Signal(str, int)
    zitiSchemeLoadFailed = Signal(str)
    zitiSchemeImportFailed = Signal(str)
    zitiStateChanged = Signal()
    zitiEnabledChangeFailed = Signal(str)  # ADR-635
    # 练单器信号
    trainersLoaded = Signal(list)
    trainersLoadFailed = Signal(str)
    trainerSegmentLoaded = Signal(dict)
    trainerSegmentLoadFailed = Signal(str)
    trainerLoadingChanged = Signal()
    trainerPreviewLoaded = Signal(str)
    trainerPreviewFailed = Signal(str)  # ADR-634
    # 字体信号
    fontsLoaded = Signal(list)
    fontsLoadFailed = Signal(str)
    fontAdded = Signal(bool, str)
    fontRemoved = Signal(bool, str)
    readerFontPathChanged = Signal()
    # OTA 更新信号（ADR-014）
    updateCheckFinished = Signal(bool, str, str)  # (available, version, error)
    updateDownloadProgress = Signal(int)  # 0-100
    updateStatusChanged = Signal(str)  # 状态文本

    def __init__(
        self,
        typing_adapter: TypingAdapter,
        text_adapter: TextAdapter,
        char_stats_adapter: CharStatsAdapter,
        upload_text_adapter: UploadTextAdapter | None = None,
        registry_adapter: "RegistryAdapter | None" = None,
        wenlai_adapter: WenlaiAdapter | None = None,
        ai_text_adapter: "AiTextAdapter | None" = None,
        local_article_adapter: LocalArticleAdapter | None = None,
        ziti_adapter: ZitiAdapter | None = None,
        trainer_adapter: TrainerAdapter | None = None,
        font_adapter: FontAdapter | None = None,
        typing_totals_gateway: TypingTotalsGateway | None = None,
        typing_history_gateway: "TypingHistoryGateway | None" = None,
        key_listener: KeyListener | None = None,
        slice_metrics_prefs_usecase: "SliceMetricsPrefsUseCase | None" = None,
        slice_progress_usecase: "SliceProgressUseCase | None" = None,
        ott_segment_provider_factory: "OttSegmentProviderFactory | None" = None,
        update_adapter: "UpdateAdapter | None" = None,
        open_library_view_state_store: "ExpandedStateStore | None" = None,
    ):
        super().__init__()
        # 开源文库分组列表模型（扁平行 + 虚拟化 + 展开状态持久化）
        self._open_library_model = OpenLibraryListModel(
            open_library_view_state_store, parent=self
        )
        self._typing_adapter = typing_adapter
        self._text_adapter = text_adapter
        self._char_stats_adapter = char_stats_adapter
        self._upload_text_adapter = upload_text_adapter
        self._registry_adapter = registry_adapter
        self._wenlai_adapter = wenlai_adapter
        self._ai_text_adapter = ai_text_adapter
        self._local_article_adapter = local_article_adapter
        self._ziti_adapter = ziti_adapter
        self._trainer_adapter = trainer_adapter
        self._font_adapter = font_adapter
        self._typing_totals_gateway = typing_totals_gateway
        self._typing_history_gateway = typing_history_gateway
        self._trend_period = "day"
        self._key_listener = key_listener
        self._slice_metrics_prefs_usecase = slice_metrics_prefs_usecase
        self._slice_progress_usecase = slice_progress_usecase
        # OttSegmentProvider 工厂由 container.py 装配注入（复用同一实现，参数每次实例化）
        self._ott_segment_provider_factory = ott_segment_provider_factory
        self._update_adapter = update_adapter
        self._update_available = False
        self._update_version = ""
        self._is_special_platform = key_listener is not None
        self._lower_pane_focused = False
        self._text_id = 0
        self._pending_history_segment_label = ""
        self._pending_history_score_text = ""
        self._pending_restored_progress: dict | None = None
        self._current_shuffle_seed: int | None = None
        self._progress_key_text: str = ""  # 全文乱序前的原文，用于进度存储 key
        self._progress_key_override: str = ""  # 显式覆盖进度 key（如本地文库全文乱序）
        self._cached_devices: list[dict] | None = None
        self._refreshing_devices = False  # ADR-470：键盘设备扫描在飞标志
        self._reader_font_path = self._load_reader_font_path()

        # 载文协调器
        self._coordinator = TextLoadCoordinator(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            wenlai_adapter=wenlai_adapter,
            local_article_adapter=local_article_adapter,
            trainer_adapter=trainer_adapter,
        )

        self._connect_typing_signals()
        self._connect_text_load_signals()
        self._connect_char_stats_signals()
        self._connect_upload_signals()
        self._connect_registry_signals()
        self._connect_wenlai_signals()
        self._connect_ai_text_signals()
        self._connect_local_article_signals()
        self._connect_ziti_signals()
        self._connect_trainer_signals()
        self._connect_font_signals()
        self._connect_key_listener()
        self._connect_update_signals()

        self.specialPlatformConfirmed.emit(self._is_special_platform)
        log_info(f"[Bridge] 检测到平台特殊性: {self._is_special_platform}")

    def _clear_text_id(self) -> None:
        """清空 text_id（分片/乱序/自定义文本不提交成绩）。"""
        self._coordinator.clear_text_id(self)

    def _clear_wenlai_active(self) -> None:
        """退出晴发文当前文本状态（切到其他来源时调用）。"""
        if self._wenlai_adapter:
            self._wenlai_adapter.clear_active()

    def _clear_local_article_active(self) -> None:
        """失效本地长文进行中的异步结果（切到其他来源时调用）。"""
        if self._local_article_adapter:
            self._local_article_adapter.clear_active()

    def _clear_trainer_active(self) -> None:
        """失效练单器进行中的异步结果（切到其他来源时调用）。"""
        if self._trainer_adapter:
            self._trainer_adapter.clear_active()

    def _reset_session_for_standard_load(self) -> None:
        """普通载文先清掉特殊来源会话，后续 textId 回填再确认资格。"""
        self._coordinator.reset_session_for_standard_load(self)

    def _connect_typing_signals(self) -> None:
        self._typing_adapter.typeSpeedChanged.connect(self.typeSpeedChanged.emit)
        self._typing_adapter.keyStrokeChanged.connect(self.keyStrokeChanged.emit)
        self._typing_adapter.codeLengthChanged.connect(self.codeLengthChanged.emit)
        self._typing_adapter.charNumChanged.connect(self._on_char_num_changed)
        self._typing_adapter.totalTimeChanged.connect(self.totalTimeChanged.emit)
        self._typing_adapter.readOnlyChanged.connect(self.readOnlyChanged.emit)
        self._typing_adapter.typingEnded.connect(self._on_typing_ended)
        self._typing_adapter.historyRecordUpdated.connect(self._on_history_record)
        self._typing_adapter.keyAccuracyChanged.connect(self.keyAccuracyChanged.emit)
        self._typing_adapter.pauseChanged.connect(self._on_typing_pause_changed)

    def _on_char_num_changed(self) -> None:
        self.charNumChanged.emit()
        self.windowTitleChanged.emit()

    def _on_history_record(self, record: dict) -> None:
        # ADR-722：回包非 dict 不裸崩，深拷贝断别名再补段号/成绩。
        if not isinstance(record, dict):
            return
        record = _deep_copy_dict(record)
        if self._pending_history_segment_label or self._pending_history_score_text:
            if self._pending_history_segment_label:
                record["segmentNo"] = self._pending_history_segment_label
            if self._pending_history_score_text:
                record["scoreText"] = self._pending_history_score_text
        self._pending_history_segment_label = ""
        self._pending_history_score_text = ""
        # ADR-682：两边独立落盘、任一失败暂存待重试（网关内
        # 捕获 OSError），不抛穿槽函数、不让一边成功另一边
        # 连尝试机会都没有；信号照常发出，读路径含暂存数据。
        if self._typing_totals_gateway:
            char_count = self._safe_record_char_count(record)
            if not self._typing_totals_gateway.record_session(char_count):
                log_warning("打字字数汇总暂未落盘，将在下次记录时重试")
            self.typingTotalsChanged.emit()
        if self._typing_history_gateway:
            if not self._typing_history_gateway.append_record(record):
                log_warning("打字历史记录暂未落盘，将在下次记录时重试")
            self.typingHistoryChanged.emit()
            self.typingHistorySummaryChanged.emit()
        self.historyRecordUpdated.emit(record)

    def flush_pending_session_data(self) -> None:
        """退出前重试暂存落盘（ADR-682 历史/汇总，ADR-683
        分片进度/指标偏好/展开状态，ADR-684 练单器/本地文章
        当前段与 runtime_config，ADR-685 源状态）。"""
        if self._typing_totals_gateway:
            self._typing_totals_gateway.flush_pending()
        if self._typing_history_gateway:
            self._typing_history_gateway.flush_pending()
        if self._slice_progress_usecase:
            self._slice_progress_usecase.flush_pending()
        if self._slice_metrics_prefs_usecase:
            self._slice_metrics_prefs_usecase.flush_pending()
        self._open_library_model.flush_pending_expanded()
        for adapter in (self._trainer_adapter, self._local_article_adapter):
            flush = getattr(adapter, "flush_pending_progress", None)
            if callable(flush):
                flush()
        runtime_config = getattr(self._text_adapter, "runtime_config", None)
        flush_config = getattr(runtime_config, "flush_pending", None)
        if callable(flush_config):
            flush_config()
        flush_status = getattr(self._registry_adapter, "flush_pending_status", None)
        if callable(flush_status):
            flush_status()

    def _on_typing_ended(self) -> None:
        if self._typing_adapter.is_slice_mode():
            idx = _clean_int(self._typing_adapter.slice_index)
            total = _clean_int(self._typing_adapter.slice_total)
            self._pending_history_segment_label = f"{idx}/{total}"
        elif self._wenlai_adapter and self._wenlai_adapter.is_active:
            self._pending_history_segment_label = self.wenlaiSegmentLabel
        else:
            # 剪贴板段号优先于文本 ID / “1”兜底：剪贴板载文 text_id 为空，
            # 此时若直接回退到“1”会丢掉真实段号。
            seg_no = clean_bounded_text(self._text_adapter.segment_no, 128)
            text_id = clean_text_id(self._text_id)
            if seg_no:
                self._pending_history_segment_label = seg_no
            else:
                self._pending_history_segment_label = (
                    str(text_id) if text_id > 0 else "1"
                )
        self._pending_history_score_text = self._build_current_score_plain_text()
        self.typingEnded.emit()

    def _on_typing_pause_changed(self) -> None:
        self.typingPausedChanged.emit()
        self.windowTitleChanged.emit()

    def _build_current_score_plain_text(self) -> str:
        """构建当前会话的可复制成绩。"""
        score_text = self._typing_adapter.get_score_plain_text()
        if not isinstance(score_text, str):
            return ""
        segment_prefix = self._current_score_segment_prefix()
        if not score_text or not segment_prefix:
            return score_text
        if score_text.startswith(f"{segment_prefix} "):
            return score_text
        return f"{segment_prefix} {score_text}"

    def _current_score_segment_prefix(self) -> str:
        """返回当前段号的文本前缀（用于 scoreText）。"""
        # 晴发文：使用服务端返回的段号
        if self._wenlai_adapter and self._wenlai_adapter.is_active:
            current_text = self._wenlai_adapter.current_text
            if current_text:
                mark = clean_bounded_text(
                    getattr(current_text, "mark", ""), _MAX_TITLE_CHARS
                )
                if mark:
                    return f"段{mark}"
                sort_num = _clean_int(getattr(current_text, "sort_num", 0))
                if sort_num > 0:
                    return f"第{sort_num}段"
                progress = clean_bounded_text(
                    getattr(current_text, "progress_text", ""), _MAX_TITLE_CHARS
                )
                return f"段{progress}" if progress else ""
        # 分片载文/练单器/本地文库：使用本地段号
        if self._typing_adapter.is_slice_mode():
            idx = _clean_int(self._typing_adapter.slice_index)
            total = _clean_int(self._typing_adapter.slice_total)
            if idx > 0 and total > 0:
                return f"第{idx}/{total}段"
        # 剪贴板段号兜底（群赛文三行格式），优先于文本 ID 兜底。
        seg_no = clean_bounded_text(self._text_adapter.segment_no, 128)
        if seg_no:
            return f"第{seg_no}段"
        # 普通模式：使用文本ID作为段号（如果有）
        text_id = clean_text_id(self._text_id)
        if text_id > 0:
            return f"第{text_id}段"
        # 回退
        return "第1段"

    @staticmethod
    def _safe_record_char_count(record: dict) -> int:
        if not isinstance(record, dict):
            return 0
        return clamp_integral(record.get("charNum", 0), 0, MAX_QT_INT, 0)

    def _connect_text_load_signals(self) -> None:
        self._text_adapter.textLoaded.connect(self._on_standard_text_loaded)
        self._text_adapter.textLoadFailed.connect(self._on_standard_text_load_failed)

    def _on_standard_text_loaded(
        self, text: str, text_id: int, source_label: str
    ) -> None:
        self._coordinator.on_standard_text_loaded(text, text_id, source_label, self)

    def _on_standard_text_load_failed(self, message: str) -> None:
        self.textLoadFailed.emit(
            clean_bounded_text(message, _MAX_TITLE_CHARS) or "载文失败"
        )

    def _connect_char_stats_signals(self) -> None:
        self._char_stats_adapter.weakestCharsLoaded.connect(
            self.weakestCharsLoaded.emit
        )
        self._char_stats_adapter.weakestCharsLoadFailed.connect(
            self.weakestCharsLoadFailed.emit
        )
        self._char_stats_adapter.weakPracticeGenerated.connect(
            self.weakPracticeGenerated.emit
        )
        self._char_stats_adapter.weakPracticeFailed.connect(
            self.weakPracticeFailed.emit
        )
        self._char_stats_adapter.charStatsSyncExported.connect(
            self.charStatsSyncExported.emit
        )
        self._char_stats_adapter.charStatsSyncImported.connect(
            self.charStatsSyncImported.emit
        )
        self._char_stats_adapter.charStatsSyncBatchImported.connect(
            self.charStatsSyncBatchImported.emit
        )
        self._char_stats_adapter.charStatsSyncExportFailed.connect(
            self.charStatsSyncExportFailed.emit
        )
        self._char_stats_adapter.charStatsSyncImportFailed.connect(
            self.charStatsSyncImportFailed.emit
        )
        self._char_stats_adapter.charStatsSyncRestoreFailed.connect(
            self.charStatsSyncRestoreFailed.emit
        )
        self._char_stats_adapter.charStatsSyncRestorePreviewed.connect(
            self.charStatsSyncRestorePreviewed.emit
        )
        self._char_stats_adapter.charStatsSyncRestored.connect(
            self.charStatsSyncRestored.emit
        )
        self._char_stats_adapter.charStatsReportLoaded.connect(
            self.charStatsReportLoaded.emit
        )
        self._char_stats_adapter.charStatsReportFailed.connect(
            self.charStatsReportFailed.emit
        )
        self._char_stats_adapter.charStatsReportExported.connect(
            self.charStatsReportExported.emit
        )
        self._char_stats_adapter.charStatsReportExportFailed.connect(
            self.charStatsReportExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyTrendLoaded.connect(
            self.charStatsDailyTrendLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyTrendFailed.connect(
            self.charStatsDailyTrendFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRankingLoaded.connect(
            self.charStatsDailyRankingLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyRankingFailed.connect(
            self.charStatsDailyRankingFailed.emit
        )
        self._char_stats_adapter.charStatsDailyTrendExported.connect(
            self.charStatsDailyTrendExported.emit
        )
        self._char_stats_adapter.charStatsDailyTrendExportFailed.connect(
            self.charStatsDailyTrendExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRankingExported.connect(
            self.charStatsDailyRankingExported.emit
        )
        self._char_stats_adapter.charStatsDailyRankingExportFailed.connect(
            self.charStatsDailyRankingExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailExported.connect(
            self.charStatsDailyDetailExported.emit
        )
        self._char_stats_adapter.charStatsDailyDetailExportFailed.connect(
            self.charStatsDailyDetailExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailImportPreviewed.connect(
            self.charStatsDailyDetailImportPreviewed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailImported.connect(
            self.charStatsDailyDetailImported.emit
        )
        self._char_stats_adapter.charStatsDailyDetailFailed.connect(
            self.charStatsDailyDetailFailed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailRestorePreviewed.connect(
            self.charStatsDailyDetailRestorePreviewed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailRestored.connect(
            self.charStatsDailyDetailRestored.emit
        )
        self._char_stats_adapter.charStatsDailyDetailRestoreFailed.connect(
            self.charStatsDailyDetailRestoreFailed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailDeletePreviewed.connect(
            self.charStatsDailyDetailDeletePreviewed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailDeleted.connect(
            self.charStatsDailyDetailDeleted.emit
        )
        self._char_stats_adapter.charStatsDailyDetailDeleteFailed.connect(
            self.charStatsDailyDetailDeleteFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeSummaryLoaded.connect(
            self.charStatsDailyRangeSummaryLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyRangeSummaryFailed.connect(
            self.charStatsDailyRangeSummaryFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeSummaryExported.connect(
            self.charStatsDailyRangeSummaryExported.emit
        )
        self._char_stats_adapter.charStatsDailyRangeSummaryExportFailed.connect(
            self.charStatsDailyRangeSummaryExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeRankingLoaded.connect(
            self.charStatsDailyRangeRankingLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyRangeRankingFailed.connect(
            self.charStatsDailyRangeRankingFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeRankingExported.connect(
            self.charStatsDailyRangeRankingExported.emit
        )
        self._char_stats_adapter.charStatsDailyRangeRankingExportFailed.connect(
            self.charStatsDailyRangeRankingExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeComparisonLoaded.connect(
            self.charStatsDailyRangeComparisonLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyRangeComparisonFailed.connect(
            self.charStatsDailyRangeComparisonFailed.emit
        )
        self._char_stats_adapter.charStatsDailyRangeComparisonExported.connect(
            self.charStatsDailyRangeComparisonExported.emit
        )
        self._char_stats_adapter.charStatsDailyRangeComparisonExportFailed.connect(
            self.charStatsDailyRangeComparisonExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyCharHistoryLoaded.connect(
            self.charStatsDailyCharHistoryLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyCharHistoryFailed.connect(
            self.charStatsDailyCharHistoryFailed.emit
        )
        self._char_stats_adapter.charStatsDailyCharHistoryExported.connect(
            self.charStatsDailyCharHistoryExported.emit
        )
        self._char_stats_adapter.charStatsDailyCharHistoryExportFailed.connect(
            self.charStatsDailyCharHistoryExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyDetailGuardedExported.connect(
            self.charStatsDailyDetailGuardedExported.emit
        )
        self._char_stats_adapter.charStatsDailyDetailGuardBlocked.connect(
            self.charStatsDailyDetailGuardBlocked.emit
        )
        self._char_stats_adapter.charStatsDailyDetailGuardedExportFailed.connect(
            self.charStatsDailyDetailGuardedExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyExportLedgerLoaded.connect(
            self.charStatsDailyExportLedgerLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyExportLedgerFailed.connect(
            self.charStatsDailyExportLedgerFailed.emit
        )
        self._char_stats_adapter.charStatsDailyExportLedgerExported.connect(
            self.charStatsDailyExportLedgerExported.emit
        )
        self._char_stats_adapter.charStatsDailyExportLedgerExportFailed.connect(
            self.charStatsDailyExportLedgerExportFailed.emit
        )
        self._char_stats_adapter.charStatsDailyImportReceiptsLoaded.connect(
            self.charStatsDailyImportReceiptsLoaded.emit
        )
        self._char_stats_adapter.charStatsDailyImportReceiptsFailed.connect(
            self.charStatsDailyImportReceiptsFailed.emit
        )
        self._char_stats_adapter.charStatsDailyImportReceiptsExported.connect(
            self.charStatsDailyImportReceiptsExported.emit
        )
        self._char_stats_adapter.charStatsDailyImportReceiptsExportFailed.connect(
            self.charStatsDailyImportReceiptsExportFailed.emit
        )

    def _connect_upload_signals(self) -> None:
        if self._upload_text_adapter:
            self._upload_text_adapter.uploadFinished.connect(self.uploadResult.emit)
            self._upload_text_adapter.configUpdated.connect(self._on_config_updated)

    def _on_config_updated(self) -> None:
        self._text_adapter.refresh_runtime_config()
        self.defaultTextSourceKeyChanged.emit()

    def _connect_registry_signals(self) -> None:
        if self._registry_adapter:
            self._registry_adapter.reposChanged.connect(self.reposChanged.emit)
            self._registry_adapter.reposLoadFailed.connect(self.reposLoadFailed.emit)
            if hasattr(self._registry_adapter, "repoMaterializeFailed"):
                self._registry_adapter.repoMaterializeFailed.connect(
                    self.repoMaterializeFailed.emit
                )
            if hasattr(self._registry_adapter, "repoManifestPreviewed"):
                self._registry_adapter.repoManifestPreviewed.connect(
                    self.repoManifestPreviewed.emit
                )
            if hasattr(self._registry_adapter, "registryIndexLoaded"):
                self._registry_adapter.registryIndexLoaded.connect(
                    self.registryIndexLoaded.emit
                )
            if hasattr(self._registry_adapter, "registryIndexFailed"):
                self._registry_adapter.registryIndexFailed.connect(
                    self.registryIndexFailed.emit
                )
            self._registry_adapter.entriesLoaded.connect(
                self.registryFederatedEntriesLoaded.emit
            )
            self._registry_adapter.entriesLoadFailed.connect(
                self.registryFederatedEntriesLoadFailed.emit
            )
            self._registry_adapter.entriesLoadingChanged.connect(
                self.registryFederatedEntriesLoadingChanged.emit
            )
            self._registry_adapter.refreshingAuthorityChanged.connect(
                self.refreshingFederatedSourceChanged.emit
            )
            if hasattr(self._registry_adapter, "refreshingAuthoritiesChanged"):
                self._registry_adapter.refreshingAuthoritiesChanged.connect(
                    self.refreshingFederatedSourcesChanged.emit
                )
            if hasattr(self._registry_adapter, "sourceStatusChanged"):
                self._registry_adapter.sourceStatusChanged.connect(
                    self.federatedSourceStatusChanged.emit
                )

    def _connect_wenlai_signals(self) -> None:
        if not self._wenlai_adapter:
            return
        self._wenlai_adapter.textLoaded.connect(self._on_wenlai_text_loaded)
        self._wenlai_adapter.loadFailed.connect(self._on_wenlai_load_failed)
        self._wenlai_adapter.loadingChanged.connect(self.wenlaiLoadingChanged.emit)
        self._wenlai_adapter.loginResult.connect(self.wenlaiLoginResult.emit)
        self._wenlai_adapter.loginStateChanged.connect(
            self.wenlaiLoginStateChanged.emit
        )
        self._wenlai_adapter.configChanged.connect(self._on_wenlai_config_changed)
        self._wenlai_adapter.difficultiesLoaded.connect(
            self.wenlaiDifficultiesLoaded.emit
        )
        self._wenlai_adapter.categoriesLoaded.connect(self.wenlaiCategoriesLoaded.emit)
        self._wenlai_adapter.optionsLoadFailed.connect(
            self.wenlaiOptionsLoadFailed.emit
        )

    def _connect_ai_text_signals(self) -> None:
        if not self._ai_text_adapter:
            return
        self._ai_text_adapter.textChunk.connect(self._on_ai_text_chunk)
        self._ai_text_adapter.textGenerated.connect(self._on_ai_text_generated)
        self._ai_text_adapter.generationFailed.connect(self._on_ai_text_failed)
        self._ai_text_adapter.loadingChanged.connect(self.aiTextLoadingChanged.emit)
        self._ai_text_adapter.configChanged.connect(self.aiConfigChanged.emit)

    def _on_ai_text_chunk(self, chunk: str) -> None:
        """流式：每收到一块文本，发射累积全文信号供 QML 实时显示。"""
        if not isinstance(chunk, str):
            return
        self._ai_stream_text = getattr(self, "_ai_stream_text", "") + chunk
        self.aiTextPartial.emit(self._ai_stream_text)

    def _on_ai_text_generated(self, text: str, title: str) -> None:
        """AI 文本生成完成，走 loadFullText 载入。"""
        self._ai_stream_text = ""
        if not isinstance(text, str):
            self.aiTextFailed.emit("AI 生成失败")
            return
        self.loadFullText(text, "ai_recommend", clean_bounded_text(title, 512))

    def _on_ai_text_failed(self, message: str) -> None:
        self._ai_stream_text = ""
        # ADR-634 空文案兜底；ADR-718 非 str/超长文案有界化。
        self.aiTextFailed.emit(
            message[:512] if isinstance(message, str) and message else "AI 生成失败"
        )

    def _connect_local_article_signals(self) -> None:
        if not self._local_article_adapter:
            return
        self._local_article_adapter.localArticlesLoaded.connect(
            self.localArticlesLoaded.emit
        )
        self._local_article_adapter.localArticlesLoadFailed.connect(
            self.localArticlesLoadFailed.emit
        )
        self._local_article_adapter.localArticleSegmentLoaded.connect(
            self._on_local_article_segment_loaded
        )
        self._local_article_adapter.localArticleSegmentLoadFailed.connect(
            self._on_local_article_segment_load_failed
        )
        self._local_article_adapter.localArticleLoadingChanged.connect(
            self.localArticleLoadingChanged.emit
        )
        self._local_article_adapter.localArticleDeleted.connect(
            self.localArticleDeleted.emit
        )
        self._local_article_adapter.localArticleRenamed.connect(
            self.localArticleRenamed.emit
        )
        self._local_article_adapter.localArticlePreviewLoaded.connect(
            self.localArticlePreviewLoaded.emit
        )
        self._local_article_adapter.localArticlePreviewFailed.connect(
            self.localArticlePreviewFailed.emit
        )

    def _connect_ziti_signals(self) -> None:
        if not self._ziti_adapter:
            return
        self._ziti_adapter.schemesLoaded.connect(self.zitiSchemesLoaded.emit)
        self._ziti_adapter.schemesLoadFailed.connect(self.zitiSchemesLoadFailed.emit)
        self._ziti_adapter.schemeLoaded.connect(self.zitiSchemeLoaded.emit)
        self._ziti_adapter.schemeLoadFailed.connect(self.zitiSchemeLoadFailed.emit)
        self._ziti_adapter.schemeImportFailed.connect(self.zitiSchemeImportFailed.emit)
        self._ziti_adapter.zitiStateChanged.connect(self.zitiStateChanged.emit)

    def _connect_trainer_signals(self) -> None:
        if not self._trainer_adapter:
            return
        self._trainer_adapter.trainersLoaded.connect(self.trainersLoaded.emit)
        self._trainer_adapter.trainersLoadFailed.connect(self.trainersLoadFailed.emit)
        self._trainer_adapter.trainerSegmentLoaded.connect(
            self._on_trainer_segment_loaded
        )
        self._trainer_adapter.trainerSegmentLoadFailed.connect(
            self._on_trainer_segment_load_failed
        )
        self._trainer_adapter.trainerLoadingChanged.connect(
            self.trainerLoadingChanged.emit
        )
        self._trainer_adapter.trainerPreviewLoaded.connect(
            self.trainerPreviewLoaded.emit
        )
        self._trainer_adapter.trainerPreviewFailed.connect(
            self.trainerPreviewFailed.emit
        )

    def _connect_font_signals(self) -> None:
        if not self._font_adapter:
            return
        self._font_adapter.fontsLoaded.connect(self.fontsLoaded.emit)
        self._font_adapter.fontsLoadFailed.connect(self.fontsLoadFailed.emit)
        self._font_adapter.fontAdded.connect(self.fontAdded.emit)
        self._font_adapter.fontRemoved.connect(self.fontRemoved.emit)

    def _on_trainer_segment_loaded(self, payload: dict) -> None:
        if not isinstance(payload, dict):
            return
        segment_index = payload.get("index")
        trainer_id = payload.get("trainerId")
        if not self._coordinator.is_current_request(
            "trainer",
            trainer_id if isinstance(trainer_id, str) else "",
            segment_index
            if isinstance(segment_index, int)
            and not isinstance(segment_index, bool)
            and segment_index
            else None,
        ):
            return
        self._coordinator.complete_request()
        self._coordinator.on_trainer_segment_loaded(payload, self)
        self._restore_pending_progress()
        self._update_progress_current_slice()

    def _on_trainer_segment_load_failed(self, message: str) -> None:
        if (
            self._coordinator.request_state != "active"
            or self._coordinator.current_request_source != "trainer"
        ):
            return
        self._coordinator.fail_request()
        self._pending_restored_progress = None
        self.trainerSegmentLoadFailed.emit(
            message[:512]
            if isinstance(message, str) and message
            else "加载练单器段落失败"
        )

    def _on_local_article_segment_loaded(self, payload: dict) -> None:
        if not isinstance(payload, dict):
            return
        segment_index = payload.get("index")
        article_id = payload.get("articleId")
        if not self._coordinator.is_current_request(
            "local",
            article_id if isinstance(article_id, str) else "",
            segment_index
            if isinstance(segment_index, int)
            and not isinstance(segment_index, bool)
            and segment_index
            else None,
        ):
            return
        self._coordinator.complete_request()
        self._coordinator.on_local_article_segment_loaded(payload, self)
        self._restore_pending_progress()
        self._update_progress_current_slice()

    def _on_local_article_segment_load_failed(self, message: str) -> None:
        if (
            self._coordinator.request_state != "active"
            or self._coordinator.current_request_source != "local"
        ):
            return
        self._coordinator.fail_request()
        self._pending_restored_progress = None
        self.localArticleSegmentLoadFailed.emit(
            message[:512]
            if isinstance(message, str) and message
            else "加载本地长文片段失败"
        )

    def _restore_pending_progress(self) -> None:
        """source-based 路径恢复历史进度（达标次数 + per-slice 指标）。

        不删除存储中的进度条目——由 collectSliceResult 在用户完成一段后自然覆盖。
        这样即使用户继续进度后未完成一段就关闭应用，进度也不会丢失。

        SessionContext 状态的读写全部收敛到 TypingAdapter.restore_slice_progress
        （Bridge 禁止直接访问 SessionContext），本方法只透传 rp dict 并清理自身瞬态。
        """
        if not isinstance(self._pending_restored_progress, dict):
            self._pending_restored_progress = None
            return
        if not self._pending_restored_progress:
            return
        self._typing_adapter.restore_slice_progress(self._pending_restored_progress)
        self._pending_restored_progress = None

    def _on_wenlai_config_changed(self) -> None:
        self.wenlaiConfigChanged.emit()
        self.wenlaiSegmentLabelChanged.emit()
        self.windowTitleChanged.emit()

    def _on_wenlai_load_failed(self, message: str) -> None:
        self._coordinator.pending_wenlai_score_text = ""
        self.wenlaiLoadFailed.emit(
            clean_bounded_text(message, _MAX_TITLE_CHARS) or "晴发文载文失败"
        )

    def _on_wenlai_text_loaded(self, text: str, title: str) -> None:
        self._coordinator.on_wenlai_text_loaded(text, title, self)

    def _connect_key_listener(self) -> None:
        if self._key_listener:
            self._key_listener.keyPressed.connect(self.on_key_received)

    def _connect_update_signals(self) -> None:
        """连接 OTA 更新适配层信号（ADR-014）。"""
        if not self._update_adapter:
            return
        self._update_adapter.checkFinished.connect(self._on_update_check_finished)
        self._update_adapter.downloadProgress.connect(self.updateDownloadProgress.emit)
        self._update_adapter.statusChanged.connect(self.updateStatusChanged.emit)

    def _on_update_check_finished(
        self, available: bool, version: str, error: str
    ) -> None:
        # ADR-715：信号载荷形状收口，容器/十万字不进 QML 属性。
        available = available is True
        version = version if isinstance(version, str) and len(version) <= 128 else ""
        error = clean_bounded_text(error, 512)
        self._update_available = available
        self._update_version = version if available else ""
        self.updateCheckFinished.emit(available, version, error)

    @Slot()
    def checkForUpdate(self) -> None:
        """手动检查更新（强制）。

        ADR-632：无更新适配器时回失败信号——QML 点下已置检查中标志，
        静默返回会让转圈永久停留、按钮永久禁用。
        """
        if self._update_adapter:
            self._update_adapter.check_now()
        else:
            self.updateCheckFinished.emit(False, "", "更新检查不可用")

    @Slot(str)
    def downloadAndInstallUpdate(self, version: str) -> None:
        """下载并安装指定版本。无适配器时回失败状态（ADR-632 同款）。"""
        if not isinstance(version, str) or not version.strip() or len(version) > 128:
            self.updateStatusChanged.emit("error:更新版本无效")
            return
        if self._update_adapter:
            self._update_adapter.download_and_install(version)
        else:
            self.updateStatusChanged.emit("error:更新下载不可用")

    @Slot()
    def dismissUpdate(self) -> None:
        """关闭更新提示。"""
        self._update_available = False
        self._update_version = ""
        if self._update_adapter:
            self._update_adapter.dismiss()
        self.updateStatusChanged.emit("")

    @Property(QObject, constant=True)
    def openLibraryModel(self) -> QObject:  # noqa: N802
        """开源文库分组列表模型（RepoEntriesPanel 的 ListView model）。"""
        return self._open_library_model

    @Property(str, constant=True)
    def currentVersion(self) -> str:
        if self._update_adapter:
            return clean_bounded_text(self._update_adapter.current_version, 128)
        try:
            from src.backend.version import APP_VERSION

            return clean_bounded_text(APP_VERSION, 128) or "0.1.0"
        except ImportError:
            return "0.1.0"

    @Property(bool, notify=updateStatusChanged)
    def updateAvailable(self) -> bool:
        return self._update_available is True

    @Property(str, notify=updateStatusChanged)
    def updateVersion(self) -> str:
        return clean_bounded_text(self._update_version, 128)

    def trigger_auto_update_check(self) -> None:
        """启动时自动检查（失败静默；QApplication 就绪后由 main.py 调用）。"""
        if self._update_adapter:
            self._update_adapter.start_auto_check()

    def on_key_received(self, keyCode: int, deviceName: str) -> None:
        # ADR-715：设备回调形状收口，非 int 键码不进统计链。
        # ADR-722：键码钳 Qt 界，巨数/负数不派发。
        if (
            isinstance(keyCode, bool)
            or not isinstance(keyCode, int)
            or not 0 <= keyCode <= MAX_QT_INT
        ):
            return
        if not self._lower_pane_focused or KeyCodes.is_modifier(keyCode):
            return

        # 导航键（方向键/Home/End/PgUp/PgDn/Insert/Delete）不产生文本，
        # 不应影响码长（key_stroke_count）和击键统计
        if KeyCodes.is_navigation(keyCode):
            return

        if (
            not self._typing_adapter.is_started
            and not self._typing_adapter.text_read_only
            and not KeyCodes.is_backspace(keyCode)
        ):
            self._typing_adapter.handleStartStatus(True)

        if KeyCodes.is_punctuation(keyCode):
            self._typing_adapter.recordPunctKey(keyCode)

        if KeyCodes.is_backspace(keyCode):
            self._typing_adapter.handleBackspace()
        self._typing_adapter.handlePressed()

    # 属性代理

    @Property(bool, notify=readOnlyChanged)
    def textReadOnly(self) -> bool:
        return _clean_bool(self._typing_adapter.text_read_only)

    @Property(str, notify=defaultTextSourceKeyChanged)
    def startupTextSourceKey(self) -> str:
        return clean_bounded_text(
            self._text_adapter.get_startup_source_key(), _MAX_IDENTITY_CHARS
        )

    @Property(str, constant=True)
    def defaultTextTitle(self) -> str:
        return clean_bounded_text(
            self._text_adapter.get_default_source_label(), _MAX_TITLE_CHARS
        )

    @Property(str, notify=textTitleChanged)
    def textTitle(self) -> str:
        return clean_bounded_text(self._typing_adapter.text_title, _MAX_TITLE_CHARS)

    @Property(float, notify=totalTimeChanged)
    def totalTime(self) -> float:
        return _clean_float(self._typing_adapter.total_time)

    @Property(float, notify=typeSpeedChanged)
    def typeSpeed(self) -> float:
        return _clean_float(self._typing_adapter.type_speed)

    @Property(float, notify=keyStrokeChanged)
    def keyStroke(self) -> float:
        return _clean_float(self._typing_adapter.key_stroke)

    @Property(float, notify=codeLengthChanged)
    def codeLength(self) -> float:
        return _clean_float(self._typing_adapter.code_length)

    @Property(int, notify=charNumChanged)
    def wrongNum(self) -> int:
        return _clean_int(self._typing_adapter.wrong_num)

    @Property(float, notify=keyAccuracyChanged)
    def keyAccuracy(self) -> float:
        return _clean_float(self._typing_adapter.key_accuracy)

    @Property(str, notify=charNumChanged)
    def charNum(self) -> str:
        return clean_bounded_text(self._typing_adapter.char_num, _MAX_TITLE_CHARS)

    @Property(float, notify=charNumChanged)
    def typingProgress(self) -> float:
        return min(_clean_float(self._typing_adapter.typing_progress), 1.0)

    @Property(bool, notify=typingPausedChanged)
    def typingPaused(self) -> bool:
        return _clean_bool(self._typing_adapter.is_paused)

    @Property(bool, notify=specialPlatformConfirmed)
    def isSpecialPlatform(self) -> bool:
        return self._is_special_platform is True

    @Property(bool, notify=registryFederatedEntriesLoadingChanged)
    def federatedEntriesLoading(self) -> bool:
        if self._registry_adapter:
            return _clean_bool(self._registry_adapter.entries_loading)
        return False

    @Property(str, notify=refreshingFederatedSourceChanged)
    def refreshingFederatedSource(self) -> str:
        """当前正在刷新的源 authority（'' = 无；源组头刷新动画）。"""
        if self._registry_adapter:
            return clean_identity_text(
                self._registry_adapter.refreshing_authority, _MAX_URL_CHARS
            )
        return ""

    @Property(list, notify=refreshingFederatedSourcesChanged)
    def refreshingFederatedSources(self) -> list[str]:
        """所有正在刷新的源 authority（并发时每个源组头各播一份动画）。"""
        if self._registry_adapter:
            authorities = self._registry_adapter.refreshing_authorities
            if not isinstance(authorities, (list, tuple)):
                return []
            return [
                authority
                for authority in authorities[:500]
                if is_valid_identity_text(authority, _MAX_URL_CHARS)
            ]
        return []

    @Property(int, notify=textIdChanged)
    def textId(self) -> int:
        return clean_text_id(self._text_id)

    @Property(bool, notify=scriptsEnabledChanged)
    def scriptsEnabled(self) -> bool:
        """ott-script（L3）脚本是否启用。"""
        rc = getattr(self._text_adapter, "runtime_config", None)
        ott = getattr(rc, "ott", None)
        return getattr(ott, "scripts_enabled", False) is True

    @Property(bool, notify=penalizedSpeedChanged)
    def penalizedSpeedEnabled(self) -> bool:
        """错一罚五是否开启（速度改用有效字数计算，默认关）。"""
        rc = getattr(self._text_adapter, "runtime_config", None)
        typing_cfg = getattr(rc, "typing", None)
        return getattr(typing_cfg, "penalized_speed_enabled", False) is True

    @Property(bool, notify=chordModeChanged)
    def chordModeEnabled(self) -> bool:
        """和弦模式是否开启（多个物理键组成的和弦只计逻辑击键）。"""
        rc = getattr(self._text_adapter, "runtime_config", None)
        typing_cfg = getattr(rc, "typing", None)
        return getattr(typing_cfg, "chord_mode_enabled", False) is True

    @Property(str, notify=windowTitleChanged)
    def windowTitle(self) -> str:
        return self._build_window_title()

    @Property(int, notify=typingTotalsChanged)
    def todayTypedChars(self) -> int:
        if self._typing_totals_gateway:
            return _clean_int(self._typing_totals_gateway.today_chars)
        return 0

    @Property(int, notify=typingTotalsChanged)
    def totalTypedChars(self) -> int:
        if self._typing_totals_gateway:
            return _clean_int(self._typing_totals_gateway.total_chars)
        return 0

    def _build_window_title(self) -> str:
        char_num = clean_bounded_text(self._typing_adapter.char_num, _MAX_TITLE_CHARS)
        current_text = (
            self._wenlai_adapter.current_text if self._wenlai_adapter else None
        )
        if self._wenlai_adapter and self._wenlai_adapter.is_active and current_text:
            parts = ["TypeType"]
            if self._typing_adapter.is_paused:
                parts.append("暂停")
            difficulty = clean_bounded_text(
                getattr(current_text, "difficulty_text", ""), _MAX_TITLE_CHARS
            )
            if difficulty:
                parts.append(difficulty)
            parts.append(char_num)
            title = clean_bounded_text(
                getattr(current_text, "title", ""), _MAX_TITLE_CHARS
            )
            if title:
                parts.append(title)
            return " ".join(parts)

        text_title = clean_bounded_text(
            self._typing_adapter.text_title, _MAX_TITLE_CHARS
        )
        parts = ["TypeType"]
        if self._typing_adapter.is_paused:
            parts.append("暂停")
        if char_num != "0/0":
            parts.append(char_num)
        if text_title:
            parts.append(text_title)
        return " ".join(parts)

    @Property(bool, notify=wenlaiLoadingChanged)
    def wenlaiLoading(self) -> bool:
        return (
            _clean_bool(self._wenlai_adapter.text_loading)
            if self._wenlai_adapter
            else False
        )

    @Property(bool, notify=wenlaiLoginStateChanged)
    def wenlaiLoggedIn(self) -> bool:
        return (
            _clean_bool(self._wenlai_adapter.logged_in)
            if self._wenlai_adapter
            else False
        )

    @Property(str, notify=wenlaiLoginStateChanged)
    def wenlaiCurrentUser(self) -> str:
        return (
            clean_bounded_text(self._wenlai_adapter.current_user, _MAX_TITLE_CHARS)
            if self._wenlai_adapter
            else ""
        )

    @Property(bool, notify=wenlaiConfigChanged)
    def isWenlaiActive(self) -> bool:
        return (
            _clean_bool(self._wenlai_adapter.is_active)
            if self._wenlai_adapter
            else False
        )

    @Property(str, notify=wenlaiConfigChanged)
    def wenlaiSegmentMode(self) -> str:
        return (
            clean_bounded_text(self._wenlai_adapter.segment_mode, _MAX_TITLE_CHARS)
            or "manual"
            if self._wenlai_adapter
            else "manual"
        )

    @Property(str, notify=wenlaiSegmentLabelChanged)
    def wenlaiSegmentLabel(self) -> str:
        current_text = (
            self._wenlai_adapter.current_text if self._wenlai_adapter else None
        )
        if (
            not self._wenlai_adapter
            or not self._wenlai_adapter.is_active
            or not current_text
        ):
            return ""
        return clean_bounded_text(
            getattr(current_text, "progress_text", ""), _MAX_TITLE_CHARS
        )

    @Property(str, notify=wenlaiConfigChanged)
    def wenlaiBaseUrl(self) -> str:
        return (
            clean_bounded_text(self._wenlai_adapter.base_url, _MAX_URL_CHARS)
            if self._wenlai_adapter
            else ""
        )

    @Property(int, notify=wenlaiConfigChanged)
    def wenlaiLength(self) -> int:
        return _clean_int(self._wenlai_adapter.length) if self._wenlai_adapter else 0

    @Property(int, notify=wenlaiConfigChanged)
    def wenlaiDifficultyLevel(self) -> int:
        return (
            _clean_int(self._wenlai_adapter.difficulty_level)
            if self._wenlai_adapter
            else 0
        )

    @Property(str, notify=wenlaiConfigChanged)
    def wenlaiCategory(self) -> str:
        return (
            clean_bounded_text(self._wenlai_adapter.category, _MAX_TITLE_CHARS)
            if self._wenlai_adapter
            else ""
        )

    @Property(bool, notify=wenlaiConfigChanged)
    def wenlaiStrictLength(self) -> bool:
        return (
            _clean_bool(self._wenlai_adapter.strict_length)
            if self._wenlai_adapter
            else False
        )

    @Property(bool, notify=localArticleLoadingChanged)
    def localArticleLoading(self) -> bool:
        if self._local_article_adapter:
            return _clean_bool(self._local_article_adapter.local_article_loading)
        return False

    @Property(bool, notify=trainerLoadingChanged)
    def trainerLoading(self) -> bool:
        if self._trainer_adapter:
            return _clean_bool(self._trainer_adapter.trainer_loading)
        return False

    @Property(bool, notify=zitiStateChanged)
    def zitiEnabled(self) -> bool:
        return _clean_bool(self._ziti_adapter.enabled) if self._ziti_adapter else False

    @Property(str, notify=zitiStateChanged)
    def zitiCurrentScheme(self) -> str:
        return (
            clean_bounded_text(self._ziti_adapter.current_scheme, _MAX_TITLE_CHARS)
            if self._ziti_adapter
            else ""
        )

    @Property(int, notify=zitiStateChanged)
    def zitiLoadedCount(self) -> int:
        return _clean_int(self._ziti_adapter.loaded_count) if self._ziti_adapter else 0

    # Slot 入口

    @Slot(str)
    def handlePinyin(self, s: str) -> None:
        pass

    @Slot()
    def handlePressed(self) -> None:
        self._typing_adapter.handlePressed()

    @Slot(result=bool)
    def toggleTypingPause(self) -> bool:
        return _clean_bool(self._typing_adapter.toggleTypingPause())

    @Slot(result=bool)
    def pauseTypingFromWindowDeactivate(self) -> bool:
        return _clean_bool(self._typing_adapter.pauseTyping())

    @Slot()
    def accumulateCorrection(self) -> None:
        self._typing_adapter.handleCorrection()

    @Slot()
    def accumulateBackspace(self) -> None:
        self._typing_adapter.handleBackspace()

    @Slot(bool)
    def setLowerPaneFocused(self, focused: bool) -> None:
        if isinstance(focused, bool):
            self._lower_pane_focused = focused

    @Slot(str, int)
    def handleCommittedText(self, s: str, growLength: int) -> None:
        # ADR-722：增量只认整数并钳 Qt 界，毒化不派发。
        grow = _integral_value(growLength)
        if isinstance(s, str) and grow is not None:
            self._typing_adapter.handleCommittedText(
                s, clamp_integral(grow, -MAX_QT_INT, MAX_QT_INT, 0)
            )

    @Slot(QQuickTextDocument)
    @Slot(QQuickTextDocument, str)
    def handleLoadedText(self, quickDoc: QQuickTextDocument, text: str = "") -> None:
        # ADR-722：容器/None 文档与非 str 正文不派发（正文不设上限）。
        if quickDoc is None or isinstance(
            quickDoc, (str, bytes, list, tuple, dict, set, int, float, bool)
        ):
            return
        if not isinstance(text, str):
            return
        self._typing_adapter.handleLoadedText(quickDoc, text)

    @Slot()
    def handleTextLoadFailed(self) -> None:
        """Release the loading lock without committing an error as practice text."""
        self._typing_adapter.handleLoadFailed()

    @Slot(bool)
    def setDarkMode(self, dark: bool) -> None:
        """同步当前主题深浅，上栏已打字符按新配色重着色（ADR-806）。"""
        self._typing_adapter.setDarkMode(dark)

    @Slot(str)
    def setTextTitle(self, title: str) -> None:
        """设置当前文本标题（用于上传）。"""
        self._typing_adapter.setTextTitle(clean_bounded_text(title, 512))
        self.windowTitleChanged.emit()
        self.textTitleChanged.emit()

    @Slot(int)
    def setTextId(self, text_id: int) -> None:
        """设置当前文本ID（用于成绩提交）。"""
        # ADR-715：非法身份回 0（None/容器此前 `> 0` 裸崩，
        # 巨数驻留且 textId 属性 emit 溢出）。
        cleaned = clean_text_id(text_id)
        self._text_id = cleaned
        self._typing_adapter.setTextId(cleaned or None)
        self.textIdChanged.emit()

    @Slot(str, str)
    @Slot(str, str, str)
    @Slot(str, str, str, int)
    def loadFullText(
        self, text: str, source_key: str = "", title: str = "", text_id: int = 0
    ) -> None:
        """全文载入（不分片），走正常文本加载路径。

        与 setupSliceMode 的区别：不进入 slice_mode。
        复用 textLoaded 信号链：QML applyLoadedText → handleLoadedText。
        """
        if not isinstance(text, str) or not text:
            return
        source_key = clean_bounded_text(source_key, 512)
        title = clean_bounded_text(title, 512)
        text_id = clean_text_id(text_id)
        self._coordinator.invalidate_request()
        # 确保退出之前可能的分片模式
        if self._typing_adapter.is_slice_mode():
            self.exitSliceMode()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._typing_adapter.prepare_for_text_load()
        self._clear_text_id()
        if text_id > 0:
            self._text_id = text_id
            self._typing_adapter.setTextId(text_id)
            self.textIdChanged.emit()
        # 设置会话状态机
        self._typing_adapter.setup_custom_session(source_key or "custom")
        display_title = title if title else "自定义文本"
        self._typing_adapter.setTextTitle(display_title)
        self.windowTitleChanged.emit()
        text = prepare_typing_text(text)
        sender = TextLoadCoordinator._build_local_sender_content(
            display_title,
            text,
            index=text_id if text_id > 0 else 0,
        )
        if sender:
            self._copy_text_to_clipboard(sender)
        self.textLoaded.emit(
            prepare_typing_text(text), text_id if text_id > 0 else -1, display_title
        )

    @Slot(str)
    def requestLoadText(self, source_key: str) -> None:
        # ADR-717：空键不冒充默认源（Adapter 同口径拒绝），且不
        # 先清会话状态再失败。
        if not is_valid_identity_text(source_key, _MAX_IDENTITY_CHARS):
            return
        if self._typing_adapter.is_slice_mode():
            return
        self._coordinator.invalidate_request()
        self._clear_wenlai_active()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._typing_adapter.prepare_for_text_load()
        self._reset_session_for_standard_load()
        self._coordinator.pending_standard_source_key = source_key
        self._text_adapter.requestLoadText(source_key)

    @Slot(result="QVariantMap")
    def clipboardImportFiles(self) -> dict:
        """剪贴板文件导入分类（ADR-852，ADR-857 分组）。

        {"kind", "urls", "groups"}：groups 是全部可认文件
        按类型分组的 [{"kind", "urls"}]（混合复制全收，
        不再只进首类）；kind/urls 是首组，旧调用方不变。
        只分类不读文件，供 MainPasteImport 在 Ctrl+V 时
        决定路由；适配器缺失/回包毒化一律回空分类。
        """
        groups = self._clipboard_import_groups()
        kind, urls = groups[0] if groups else ("", [])
        return {
            "kind": kind,
            "urls": urls,
            "groups": [{"kind": k, "urls": u} for k, u in groups],
        }

    @Slot("QVariantList", result="QVariantMap")
    def classifyImportUrls(self, urls: list) -> dict:
        """拖放 file: URL 分组分类（ADR-858，文件夹展开）。

        供 UploadDropArea 在 entered 同步判定：文件夹递归
        展开后与直拖文件合并分组，覆盖层角标报实际收下
        的个数；回包形态与 clipboardImportFiles 一致
        （{"kind", "urls", "groups"}）。适配器缺失/回包
        毒化一律回空分类（拖放拒绝，不误收）。
        """
        groups = self._classify_import_urls(urls)
        kind, first_urls = groups[0] if groups else ("", [])
        return {
            "kind": kind,
            "urls": first_urls,
            "groups": [{"kind": k, "urls": u} for k, u in groups],
        }

    @Slot(str, result=str)
    def classifyRepoUrl(self, url: str) -> str:
        """拖入链接是不是仓库订阅地址（ADR-853）。

        供 UploadDropArea 在 entered/dropped 判定：可订阅
        回规范形 manifest 地址，其余回空串（普通链接/图片
        照旧拒绝）。判定口径单点在 ott_sdk，不在 QML 再
        镜像一份规范化规则。
        """
        return classify_repo_subscription_url(url)

    @Slot(result=str)
    def clipboardRepoUrl(self) -> str:
        """剪贴板文本的仓库订阅地址判定（ADR-853）。

        供 MainPasteImport 在非跟打页 Ctrl+V 时决定路由；
        适配器缺失/回包毒化一律回空串。
        """
        return self._clipboard_repo_url()

    @Slot(result="QVariantList")
    def clipboardRepoUrls(self) -> list[str]:
        """剪贴板多行仓库订阅地址判定（ADR-864）。

        供 MainPasteImport 在非跟打页 Ctrl+V 时决定路由，
        多个链接逐个进添加订阅对话框确认；适配器缺失/
        回包毒化一律回 []。
        """
        return self._clipboard_repo_urls()

    @Slot(str)
    def requestOpenAddRepo(self, url: str) -> None:
        """请求打开添加订阅对话框并预填（ADR-853）。

        MainDropImport.routeRepo 先 push 载文页、核对
        currentPage 后调用；这里再分类一次，只发规范形，
        不认的地址不发信号（不弹空对话框惊动用户）。
        """
        normalized = classify_repo_subscription_url(url)
        if normalized:
            self.openAddRepoRequested.emit(normalized)

    def _open_text_file_url(self, arg: object) -> str:
        """单个文本文件参数 → file:// 地址，不认回空串。"""
        if not isinstance(arg, str) or not arg:
            return ""
        suffixes = (".txt", ".md", ".markdown")
        if arg.lower().startswith("file:"):
            return arg if self._dropped_file_path(arg, suffixes) else ""
        if "://" in arg or not arg.lower().endswith(suffixes):
            # https://…/x.txt 不是本地路径，不冒充文件打开。
            return ""
        from pathlib import Path

        return Path(arg).resolve().as_uri()

    def request_open_text_file(self, arg: str) -> bool:
        """请求打开命令行文本文件进导入预览（ADR-854）。"""
        return self.request_open_text_files([arg]) == 1

    def request_open_text_files(self, args: object) -> int:
        """请求打开多个文本文件进导入队列（ADR-856）。

        args 是 cli_args/信箱已校验的参数原文列表：本地
        路径或 file:// 地址。这里逐个再认扩展名（防御
        程序化调用），统一成 file:// 地址列表发
        openTextFilesRequested，MainDropImport 按拖放同路
        逐个预览。不认的跳过、全不认不发信号；返回认下
        的个数（至多 20 个）。相对路径按当前目录解析成
        绝对地址，页面切换后 cwd 变化不影响已发地址。
        """
        if not isinstance(args, (list, tuple)):
            return 0
        urls = [
            url for url in (self._open_text_file_url(arg) for arg in args[:20]) if url
        ]
        if urls:
            self.openTextFilesRequested.emit(urls)
        return len(urls)

    def request_open_import_files(self, args: object) -> int:
        """请求打开命令行/转发导入参数（ADR-859）。

        args 是 cli_args/信箱已校验的参数原文列表：文本/
        字体/快照文件或文件夹（本地路径或 file:// 地址），
        或仓库订阅链接（ADR-863，https/clone 形；ADR-864
        至多 20 个）。文件逐个统一成 file:// 地址（未知
        后缀/特殊文件跳过，防御程序化调用），经分类单点
        import_expand 分组（文件夹展开、统一封顶同拖放）；
        仓库链接逐个再分类、去重后作 repo 组，发
        openImportGroupsRequested 由 MainDropImport
        routeGroups 逐组分发（repo 组殿后进添加订阅逐个
        预填预览确认，不自动订阅）。返回收下的总数（文件
        展开后 + 仓库链接）；全不认不发信号。
        """
        if not isinstance(args, (list, tuple)):
            return 0
        urls: list[str] = []
        repo_urls: list[str] = []
        for arg in args[:180]:
            if isinstance(arg, str) and not arg.lower().startswith("file:"):
                # 本地 ott-repo.json 文件仍按快照导入（文件
                # 优先，同 ADR-853 剪贴板口径），不抢订阅。
                repo_url = classify_repo_subscription_url(arg)
                if repo_url:
                    if repo_url not in repo_urls and len(repo_urls) < 20:
                        repo_urls.append(repo_url)
                    continue
            url = self._open_import_url(arg)
            if url:
                urls.append(url)
        groups = self._validate_import_groups(_classify_import_urls_core(urls))
        if repo_urls:
            groups = [*groups, ("repo", repo_urls)]
        if not groups:
            return 0
        self.openImportGroupsRequested.emit(
            [{"kind": kind, "urls": group_urls} for kind, group_urls in groups]
        )
        return sum(len(group_urls) for _kind, group_urls in groups)

    def _open_import_url(self, arg: object) -> str:
        """单个导入参数 → file:// 地址，不认回空串（ADR-859）。

        目录判定先于后缀（x.txt 文件夹展开不误收）；
        不存在的路径按后缀照收（预览/入库报错承接，
        同拖放）；特殊文件不收。
        """
        if not isinstance(arg, str) or not arg:
            return ""
        import os
        import stat as _stat
        from pathlib import Path

        if arg.lower().startswith("file:"):
            path = file_url_to_path(arg)
            if not path:
                return ""
            url = arg
        elif "://" in arg:
            return ""
        else:
            path = arg
            url = Path(arg).resolve().as_uri()
        try:
            mode = os.stat(path).st_mode
        except OSError:
            mode = None
        if mode is not None:
            if _stat.S_ISDIR(mode):
                # 分类单点只展开绝对路径文件夹；相对 file
                # 地址（file:rel）在此钉成绝对。
                return Path(path).resolve().as_uri()
            if not _stat.S_ISREG(mode):
                return ""
        lowered = path.lower()
        if (
            lowered.endswith(ARCHIVE_SUFFIXES)
            or lowered.endswith(EPUB_SUFFIXES)
            or lowered.endswith(OFFICE_SUFFIXES)
            or lowered.endswith(RICH_TEXT_SUFFIXES)
            or lowered.endswith(PDF_SUFFIXES)
            or lowered.endswith(SUBTITLE_SUFFIXES)
            or lowered.endswith(LYRICS_SUFFIXES)
            or lowered.endswith(TABLE_SUFFIXES)
            or lowered.endswith(MAIL_SUFFIXES)
            or lowered.endswith(FB2_SUFFIXES)
            or lowered.endswith(WEB_ARCHIVE_SUFFIXES)
            or lowered.endswith(NOTEBOOK_SUFFIXES)
            or lowered.endswith(OUTLINE_SUFFIXES)
            or lowered.endswith(GETTEXT_SUFFIXES)
            or lowered.endswith(BIBLIOGRAPHY_SUFFIXES)
            or lowered.endswith(CALENDAR_CARD_SUFFIXES)
            or lowered.endswith(MARKUP_SUFFIXES)
            or lowered.endswith(SCREENPLAY_SUFFIXES)
            or lowered.endswith(MIDI_SUFFIXES)
            or lowered.endswith(OFD_SUFFIXES)
            or lowered.endswith(MOBI_SUFFIXES)
            or lowered.endswith(XLIFF_SUFFIXES)
            or lowered.endswith(FEED_SUFFIXES)
            or lowered.endswith(ENEX_SUFFIXES)
            or lowered.endswith(XPS_SUFFIXES)
            or lowered.endswith(ANKI_SUFFIXES)
            or lowered.endswith(LEGACY_OFFICE_SUFFIXES)
            or lowered.endswith(MSG_SUFFIXES)
            or lowered.endswith(VISIO_SUFFIXES)
            or lowered.endswith(DIAGRAM_SUFFIXES)
            or lowered.endswith(DXF_SUFFIXES)
            or lowered.endswith(GEO_SUFFIXES)
            or lowered.endswith(PLAYLIST_SUFFIXES)
            or lowered.endswith(SCORE_SUFFIXES)
            or lowered.endswith(LOCALIZATION_SUFFIXES)
            or lowered.endswith(POSTSCRIPT_SUFFIXES)
            or lowered.endswith(AUDIO_SUFFIXES)
            or lowered.endswith(VIDEO_SUFFIXES)
            or lowered.endswith(IMAGE_SUFFIXES)
            or lowered.endswith(MODEL_SUFFIXES)
            or lowered.endswith(DESIGN_SUFFIXES)
            or lowered.endswith(BOARD_SUFFIXES)
            or lowered.endswith(DATABASE_SUFFIXES)
            or lowered.endswith(STRUCTURED_SUFFIXES)
            or lowered.endswith(PLATFORM_SUFFIXES)
            or lowered.endswith(PACKAGE_SUFFIXES)
            or lowered.endswith(ISO_SUFFIXES)
            or lowered.endswith(CAB_SUFFIXES)
            or lowered.endswith(XAR_SUFFIXES)
            or lowered.endswith(SEVENZIP_SUFFIXES)
            or lowered.endswith(AR_CPIO_SUFFIXES)
            or lowered.endswith(MDICT_SUFFIXES)
            or lowered.endswith(STARDICT_SUFFIXES)
            or lowered.endswith(DSL_SUFFIXES)
            or lowered.endswith(DICTD_SUFFIXES)
            or lowered.endswith(XDXF_SUFFIXES)
            or lowered.endswith(TBX_SUFFIXES)
            or lowered.endswith(TEI_SUFFIXES)
            or lowered.endswith(DITA_SUFFIXES)
            or lowered.endswith(JATS_SUFFIXES)
            or lowered.endswith(DOCBOOK_SUFFIXES)
            or lowered.endswith(ABIWORD_SUFFIXES)
            or lowered.endswith(GRAPHML_SUFFIXES)
            or lowered.endswith(GEDCOM_SUFFIXES)
            or lowered.endswith(GEOJSON_SUFFIXES)
            or lowered.endswith(OSM_SUFFIXES)
            or lowered.endswith(GML_SUFFIXES)
            or lowered.endswith(DBF_SUFFIXES)
            or lowered.endswith(TCX_SUFFIXES)
            or lowered.endswith(HWPX_SUFFIXES)
            or lowered.endswith(SCRIBUS_SUFFIXES)
            or lowered.endswith(KRITA_SUFFIXES)
            or lowered.endswith(KICAD_SUFFIXES)
            or lowered.endswith(FREECAD_SUFFIXES)
            or lowered.endswith(GIMP_SUFFIXES)
            or lowered.endswith(IDML_SUFFIXES)
            or lowered.endswith(ILLUSTRATOR_SUFFIXES)
            or lowered.endswith(MMAP_SUFFIXES)
            or lowered.endswith(SMMX_SUFFIXES)
            or lowered.endswith(CXL_SUFFIXES)
            or lowered.endswith(GEXF_SUFFIXES)
            or lowered.endswith(XGMML_SUFFIXES)
            or lowered.endswith(TGF_SUFFIXES)
            or lowered.endswith(GV_SUFFIXES)
            or lowered.endswith(PAJEK_SUFFIXES)
            or lowered.endswith(SIF_SUFFIXES)
            or lowered.endswith(LEDA_SUFFIXES)
            or lowered.endswith(TULIP_SUFFIXES)
            or lowered.endswith(GDF_SUFFIXES)
            or lowered.endswith(DL_SUFFIXES)
            or lowered.endswith(PUML_SUFFIXES)
            or lowered.endswith(MMD_SUFFIXES)
            or lowered.endswith(D2_SUFFIXES)
            or lowered.endswith(BPMN_SUFFIXES)
            or lowered.endswith(DMN_SUFFIXES)
            or lowered.endswith(CMMN_SUFFIXES)
            or lowered.endswith(ARCHIMATE_SUFFIXES)
            or lowered.endswith(XMI_SUFFIXES)
            or lowered.endswith(ECORE_SUFFIXES)
            or lowered.endswith(OWL_SUFFIXES)
            or lowered.endswith(TTL_SUFFIXES)
            or lowered.endswith(JSONLD_SUFFIXES)
            or lowered.endswith(NT_SUFFIXES)
            or lowered.endswith(TRIG_SUFFIXES)
            or lowered.endswith(SPARQL_SUFFIXES)
            or lowered.endswith(GRAPHQL_SUFFIXES)
            or lowered.endswith(PROTO_SUFFIXES)
            or lowered.endswith(THRIFT_SUFFIXES)
            or lowered.endswith(CAPNP_SUFFIXES)
            or lowered.endswith(FBS_SUFFIXES)
            or lowered.endswith(AVRO_SUFFIXES)
            or lowered.endswith(XSD_SUFFIXES)
            or lowered.endswith(RNG_SUFFIXES)
            or lowered.endswith(SCH_SUFFIXES)
            or lowered.endswith(DTD_SUFFIXES)
            or lowered.endswith(RNC_SUFFIXES)
            or lowered.endswith(YANG_SUFFIXES)
            or lowered.endswith(ASN1_SUFFIXES)
            or lowered.endswith(WSDL_SUFFIXES)
            or lowered.endswith(XSLT_SUFFIXES)
            or lowered.endswith(XPROC_SUFFIXES)
            or lowered.endswith(XQUERY_SUFFIXES)
            or lowered.endswith(SCXML_SUFFIXES)
            or lowered.endswith(VXML_SUFFIXES)
            or lowered.endswith(GRXML_SUFFIXES)
            or lowered.endswith(SSML_SUFFIXES)
            or lowered.endswith(EMMA_SUFFIXES)
            or lowered.endswith(SMIL_SUFFIXES)
            or lowered.endswith(MATHML_SUFFIXES)
            or lowered.endswith(INKML_SUFFIXES)
            or lowered.endswith(N3_SUFFIXES)
            or lowered.endswith(RIF_SUFFIXES)
            or lowered.endswith(OFN_SUFFIXES)
            or lowered.endswith(OBO_SUFFIXES)
            or lowered.endswith(SHEX_SUFFIXES)
            or lowered.endswith(OMN_SUFFIXES)
            or lowered.endswith(OWX_SUFFIXES)
            or lowered.endswith(CLP_SUFFIXES)
            or lowered.endswith(DRL_SUFFIXES)
            or lowered.endswith(PROLOG_SUFFIXES)
            or lowered.endswith(MZN_SUFFIXES)
            or lowered.endswith(LP_SUFFIXES)
            or lowered.endswith(SMT2_SUFFIXES)
            or lowered.endswith(TPTP_SUFFIXES)
            or lowered.endswith(TLA_SUFFIXES)
            or lowered.endswith(ALS_SUFFIXES)
            or lowered.endswith(PML_SUFFIXES)
            or lowered.endswith(SMV_SUFFIXES)
            or lowered.endswith(PRISM_SUFFIXES)
            or lowered.endswith(MCRL2_SUFFIXES)
            or lowered.endswith(CSP_SUFFIXES)
            or lowered.endswith(LEAN_SUFFIXES)
            or lowered.endswith(COQ_SUFFIXES)
            or lowered.endswith(ISABELLE_SUFFIXES)
            or lowered.endswith(AGDA_SUFFIXES)
            or lowered.endswith(IDRIS_SUFFIXES)
            or lowered.endswith(DAFNY_SUFFIXES)
            or lowered.endswith(FSTAR_SUFFIXES)
            or lowered.endswith(ATS_SUFFIXES)
            or lowered.endswith(PVS_SUFFIXES)
            or lowered.endswith(BPL_SUFFIXES)
            or lowered.endswith(VPR_SUFFIXES)
            or lowered.endswith(MLW_SUFFIXES)
            or lowered.endswith(MAUDE_SUFFIXES)
            or lowered.endswith(K_SUFFIXES)
            or lowered.endswith(B_MACHINE_SUFFIXES)
            or lowered.endswith(VDMSL_SUFFIXES)
            or lowered.endswith(LUSTRE_SUFFIXES)
            or lowered.endswith(XTA_SUFFIXES)
            or lowered.endswith(PNML_SUFFIXES)
            or lowered.endswith(EVENTB_SUFFIXES)
            or lowered.endswith(SPTHY_SUFFIXES)
            or lowered.endswith(PV_SUFFIXES)
            or lowered.endswith(EC_SUFFIXES)
            or lowered.endswith(SPDL_SUFFIXES)
            or lowered.endswith(HLPSL_SUFFIXES)
            or lowered.endswith(VP_SUFFIXES)
            or lowered.endswith(ANB_SUFFIXES)
            or lowered.endswith(CV_SUFFIXES)
            or lowered.endswith(P_SUFFIXES)
            or lowered.endswith(DVE_SUFFIXES)
            or lowered.endswith(TTCN3_SUFFIXES)
            or lowered.endswith(STRL_SUFFIXES)
            or lowered.endswith(SDL_SUFFIXES)
            or lowered.endswith(MSC_SUFFIXES)
            or lowered.endswith(VDMPP_SUFFIXES)
            or lowered.endswith(LOTOS_SUFFIXES)
            or lowered.endswith(CAFEOBJ_SUFFIXES)
            or lowered.endswith(CASL_SUFFIXES)
            or lowered.endswith(RSL_SUFFIXES)
            or lowered.endswith(AADL_SUFFIXES)
            or lowered.endswith(SYSML_SUFFIXES)
            or lowered.endswith(G4_SUFFIXES)
            or lowered.endswith(ABNF_SUFFIXES)
            or lowered.endswith(EBNF_SUFFIXES)
            or lowered.endswith(BNF_SUFFIXES)
            or lowered.endswith(PEG_SUFFIXES)
            or lowered.endswith(LARK_SUFFIXES)
            or lowered.endswith(PEST_SUFFIXES)
            or lowered.endswith(NEARLEY_SUFFIXES)
            or lowered.endswith(PEGGY_SUFFIXES)
            or lowered.endswith(OHM_SUFFIXES)
            or lowered.endswith(LANGIUM_SUFFIXES)
            or lowered.endswith(XTEXT_SUFFIXES)
            or lowered.endswith(TEXTX_SUFFIXES)
            or lowered.endswith(JAVACC_SUFFIXES)
            or lowered.endswith(CUP_SUFFIXES)
            or lowered.endswith(JFLEX_SUFFIXES)
            or lowered.endswith(BISON_SUFFIXES)
            or lowered.endswith(FLEX_SUFFIXES)
            or lowered.endswith(RE2C_SUFFIXES)
            or lowered.endswith(RAGEL_SUFFIXES)
            or lowered.endswith(GPERF_SUFFIXES)
            or lowered.endswith(MENHIR_SUFFIXES)
            or lowered.endswith(OCAMLLEX_SUFFIXES)
            or lowered.endswith(JISON_SUFFIXES)
            or lowered.endswith(ATG_SUFFIXES)
            or lowered.endswith(SABLECC_SUFFIXES)
            or lowered.endswith(LALRPOP_SUFFIXES)
            or lowered.endswith(BNFC_SUFFIXES)
            or lowered.endswith(SDF3_SUFFIXES)
            or lowered.endswith(RASCAL_SUFFIXES)
            or lowered.endswith(ALEX_SUFFIXES)
            or lowered.endswith(JJTREE_SUFFIXES)
            or lowered.endswith(LEZER_SUFFIXES)
            or lowered.endswith(LEMON_SUFFIXES)
            or lowered.endswith(PEGEN_SUFFIXES)
            or lowered.endswith(MARPA_SUFFIXES)
            or lowered.endswith(PEGEX_SUFFIXES)
            or lowered.endswith(TREETOP_SUFFIXES)
            or lowered.endswith(CITRUS_SUFFIXES)
            or lowered.endswith(JSGF_SUFFIXES)
            or lowered.endswith(FSG_SUFFIXES)
            or lowered.endswith(ARPA_SUFFIXES)
            or lowered.endswith(MLF_SUFFIXES)
            or lowered.endswith(CTM_SUFFIXES)
            or lowered.endswith(STM_SUFFIXES)
            or lowered.endswith(RTTM_SUFFIXES)
            or lowered.endswith(UEM_SUFFIXES)
            or lowered.endswith(TRN_SUFFIXES)
            or lowered.endswith(TEXTGRID_SUFFIXES)
            or lowered.endswith(EAF_SUFFIXES)
            or lowered.endswith(EXB_SUFFIXES)
            or lowered.endswith(CHA_SUFFIXES)
            or lowered.endswith(TRS_SUFFIXES)
            or lowered.endswith(ANVIL_SUFFIXES)
            or lowered.endswith(LAB_SUFFIXES)
            or lowered.endswith(TIMIT_SUFFIXES)
            or lowered.endswith(FLEXTEXT_SUFFIXES)
            or lowered.endswith(LIFT_SUFFIXES)
            or lowered.endswith(SFM_SUFFIXES)
            or lowered.endswith(CONLLU_SUFFIXES)
            or lowered.endswith(BRAT_SUFFIXES)
            or lowered.endswith(NAF_SUFFIXES)
            or lowered.endswith(FOLIA_SUFFIXES)
            or lowered.endswith(GATE_SUFFIXES)
            or lowered.endswith(TCF_SUFFIXES)
            or lowered.endswith(CONLL_SUFFIXES)
            or lowered.endswith(MRG_SUFFIXES)
            or lowered.endswith(CONLLX_SUFFIXES)
            or lowered.endswith(CONLL09_SUFFIXES)
            or lowered.endswith(IOB_SUFFIXES)
            or lowered.endswith(BIOES_SUFFIXES)
            or lowered.endswith(CONLLUP_SUFFIXES)
            or lowered.endswith(CONLL03_SUFFIXES)
            or lowered.endswith(CONLL12_SUFFIXES)
            or lowered.endswith(PENMAN_SUFFIXES)
            or lowered.endswith(SDP_SUFFIXES)
            or lowered.endswith(BIO_SUFFIXES)
            or lowered.endswith(BMES_SUFFIXES)
            or lowered.endswith(CONLL02_SUFFIXES)
            or lowered.endswith(M2_SUFFIXES)
            or lowered.endswith(A1A2_SUFFIXES)
            or lowered.endswith(PUBTATOR_SUFFIXES)
            or lowered.endswith(FASTA_SUFFIXES)
            or lowered.endswith(FASTQ_SUFFIXES)
            or lowered.endswith(SAM_SUFFIXES)
            or lowered.endswith(GFF3_SUFFIXES)
            or lowered.endswith(BED_SUFFIXES)
            or lowered.endswith(GTF_SUFFIXES)
            or lowered.endswith(GENBANK_SUFFIXES)
            or lowered.endswith(EMBL_SUFFIXES)
            or lowered.endswith(GFA_SUFFIXES)
            or lowered.endswith(PDB_SUFFIXES)
            or lowered.endswith(XYZ_SUFFIXES)
            or lowered.endswith(MOL_SUFFIXES)
            or lowered.endswith(MOL2_SUFFIXES)
            or lowered.endswith(CIF_SUFFIXES)
            or lowered.endswith(GRO_SUFFIXES)
            or lowered.endswith(PSF_SUFFIXES)
            or lowered.endswith(PRMTOP_SUFFIXES)
            or lowered.endswith(TOP_SUFFIXES)
            or lowered.endswith(INPCRD_SUFFIXES)
            or lowered.endswith(LAMMPS_SUFFIXES)
            or lowered.endswith(POSCAR_SUFFIXES)
            or lowered.endswith(XSF_SUFFIXES)
            or lowered.endswith(CELL_SUFFIXES)
            or lowered.endswith(PARAM_SUFFIXES)
            or lowered.endswith(FDF_SUFFIXES)
            or single_compressed_kind(path)[0]
        ):
            # ADR-865/868/870/871/872/873/874/876/877/878/879/880/882/883/884/885/886/887/895/896：压缩包/单文件压缩/电子书/办公文档/富文本/PDF/字幕/歌词/表格/邮件/FictionBook/网页存档/笔记本/大纲/gettext 翻译/文献库/日历名片/标记文本/剧本/MIDI 歌词/OFD 版式文档/MOBI 电子书/XLIFF·TMX 翻译文件/RSS·Atom·RDF 订阅源/.enex 笔记导出/.xps·.oxps XPS 版式文档/.apkg·.colpkg Anki 卡组/.doc·.dot·.xls·.xlt·.ppt·.pps 旧版办公文档/.msg Outlook 邮件/.vsdx·.vsdm·.vstx·.vstm·.vssx·.vssm Visio 绘图/.drawio·.dio·.excalidraw·.svg·.svgz 图表/.dxf CAD 图纸/.kml·.kmz·.gpx 地理标注/.m3u·.m3u8·.pls·.cue·.xspf·.asx 播放列表/.musicxml·.mxl·.mscz·.mscx 乐谱/.resx·.strings·.arb·.ftl·.mo 本地化翻译
            # 钉绝对地址，分类单点展开。
            return Path(path).resolve().as_uri()
        if any(lowered.endswith(s) for s in IMPORT_KIND_SUFFIXES.values()):
            return url
        return ""

    @Slot()
    def notifyImportPreviewCancelled(self) -> None:
        """导入页取消当前预览（ADR-856）：通知队列推进。

        页面只清自己的表单；队列状态在 MainDropImport，
        经此信号得知当前文件已被跳过，载入下一个预览。
        无队列时信号无人动作。
        """
        self.importPreviewCancelled.emit()

    def _clipboard_repo_url(self) -> str:
        urls = self._clipboard_repo_urls()
        return urls[0] if urls else ""

    def _clipboard_repo_urls(self) -> list[str]:
        adapter = self._text_adapter
        classify = getattr(adapter, "clipboard_repo_urls", None)
        if callable(classify):
            try:
                result = classify()
            except Exception:
                return []
            if not isinstance(result, (list, tuple)):
                return []
            # 回包逐个再分类：毒化适配器回的任意串不得冒充
            # 订阅地址进对话框预填；去重、封顶 20。
            urls: list[str] = []
            for item in result:
                normalized = classify_repo_subscription_url(item)
                if normalized and normalized not in urls:
                    urls.append(normalized)
                    if len(urls) >= 20:
                        break
            return urls
        # 旧适配器只有单串口径（ADR-853）时回落单元素。
        classify_single = getattr(adapter, "clipboard_repo_url", None)
        if not callable(classify_single):
            return []
        try:
            result = classify_single()
        except Exception:
            return []
        normalized = classify_repo_subscription_url(result)
        return [normalized] if normalized else []

    # 分组单组上限（ADR-857）：与分类口径一致——文本队列
    # 至多 20、字体单次入库至多 100（FontAdapter）、
    # 快照批量预览至多 20（ADR-860）。
    _CLIPBOARD_GROUP_CAPS = {"text": 20, "font": 100, "snapshot": 20, "repo": 20}

    def _clipboard_import_groups(self) -> list[tuple[str, list[str]]]:
        """剪贴板分组分类校验（ADR-857）：毒化回包逐组过滤。

        优先适配器 clipboard_import_groups；旧适配器只有
        clipboard_import_files 首组口径时回落单组。同类
        多组并入一组（保持首次出现序），未知 kind/空组/
        非串 url 丢弃，全毒化回 []。
        """
        adapter = self._text_adapter
        classify = getattr(adapter, "clipboard_import_groups", None)
        if callable(classify):
            try:
                result = classify()
            except Exception:
                return []
            if not isinstance(result, (list, tuple)):
                return []
            raw_groups = result
        else:
            kind, urls = self._clipboard_import_files()
            raw_groups = [(kind, urls)] if kind else []
        return self._validate_import_groups(raw_groups)

    def _classify_import_urls(self, urls: object) -> list[tuple[str, list[str]]]:
        """拖放分组分类校验（ADR-858）：毒化回包逐组过滤。

        入参只认至多 192 条字符串 URL（ADR-859）；适配器缺 classify_
        import_urls（旧适配器）回 []，QML 回落后缀判定。
        """
        if not isinstance(urls, (list, tuple)):
            return []
        clean = [url for url in urls[:192] if isinstance(url, str) and url]
        if not clean:
            return []
        classify = getattr(self._text_adapter, "classify_import_urls", None)
        if not callable(classify):
            return []
        try:
            result = classify(clean)
        except Exception:
            return []
        if not isinstance(result, (list, tuple)):
            return []
        return self._validate_import_groups(result)

    def _validate_import_groups(
        self, raw_groups: object
    ) -> list[tuple[str, list[str]]]:
        """分组回包校验单点（ADR-857/858 剪贴板与拖放共用）。

        同类多组并入一组（保持首次出现序），未知 kind/
        空组/非串 url 丢弃，单组封顶与分类口径一致，
        全毒化回 []。
        """
        if not isinstance(raw_groups, (list, tuple)):
            return []
        merged: dict[str, list[str]] = {}
        for item in raw_groups:
            if isinstance(item, dict):
                kind, urls = item.get("kind"), item.get("urls")
            elif isinstance(item, (tuple, list)) and len(item) == 2:
                kind, urls = item
            else:
                continue
            if kind not in self._CLIPBOARD_GROUP_CAPS:
                continue
            if not isinstance(urls, (list, tuple)):
                continue
            bucket = merged.setdefault(kind, [])
            cap = self._CLIPBOARD_GROUP_CAPS[kind]
            for url in urls:
                if len(bucket) >= cap:
                    break
                if kind == "repo":
                    # 仓库组回包再分类（ADR-863）：毒化适配器
                    # 回的任意串不得冒充订阅地址进对话框。
                    url = classify_repo_subscription_url(url)
                    if not url:
                        continue
                if isinstance(url, str) and url:
                    bucket.append(url)
        return [(kind, urls) for kind, urls in merged.items() if urls]

    def _clipboard_import_files(self) -> tuple[str, list[str]]:
        adapter = self._text_adapter
        classify = getattr(adapter, "clipboard_import_files", None)
        if not callable(classify):
            return "", []
        try:
            result = classify()
        except Exception:
            return "", []
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            return "", []
        kind, urls = result
        if kind not in ("text", "font", "snapshot"):
            return "", []
        if not isinstance(urls, (list, tuple)) or not urls:
            return "", []
        clean = [url for url in urls[:192] if isinstance(url, str) and url]
        return (kind, clean) if clean else ("", [])

    @Slot()
    def loadTextFromClipboard(self) -> None:
        # ADR-852：剪贴板是字体/快照文件时不载文、不动会话，
        # 发信号由 MainPasteImport 按拖放同路导入（此前
        # ADR-849 只明说拒绝，成败承接面不在跟打页）。
        # ADR-853：整串是仓库订阅地址同理分流——把仓库主页
        # 地址当正文打没有意义，进添加订阅对话框预填预览，
        # Esc 即可取消、会话不动；其余纯文本载文不变。
        # ADR-857：混合类型或多个文本文件同理分流（kind
        # "mixed"，载荷是分组列表）——此前只进首类/首个，
        # 其余静默丢弃；单个文本文件仍直接载文不变。
        groups = self._clipboard_import_groups()
        if len(groups) == 1 and groups[0][0] in ("font", "snapshot"):
            kind, urls = groups[0]
            self.clipboardImportRequested.emit(kind, urls)
            return
        if groups and not (
            len(groups) == 1 and groups[0][0] == "text" and len(groups[0][1]) == 1
        ):
            self.clipboardImportRequested.emit(
                "mixed", [{"kind": k, "urls": u} for k, u in groups]
            )
            return
        repo_urls = self._clipboard_repo_urls()
        if repo_urls:
            self.clipboardImportRequested.emit("repo", repo_urls)
            return
        self._load_clipboard_like_text(self._text_adapter.loadTextFromClipboard)

    def _load_clipboard_like_text(self, loader) -> None:
        # 剪贴板载文与拖入纯文本（ADR-846）共用会话切换序：
        # 退出分片、作废在飞请求、清各模式激活、备载文，
        # 加载后会话状态机记剪贴板模式（不参与排行榜）。
        # 确保退出之前可能的分片模式
        if self._typing_adapter.is_slice_mode():
            self.exitSliceMode()
        self._coordinator.invalidate_request()
        self._clear_wenlai_active()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._typing_adapter.prepare_for_text_load()
        self._coordinator.pending_standard_source_key = ""
        loader()
        # 设置会话状态机
        self._typing_adapter.setup_clipboard_session()

    @Slot(str, str, str, bool, bool)
    def uploadText(
        self, title: str, content: str, sourceKey: str, toLocal: bool, toCloud: bool
    ) -> None:
        """保存文本到本地并更新配置（云端上传已移除，toCloud 参数保留兼容）。"""
        if not self._upload_text_adapter:
            self.uploadResult.emit(False, "上传功能未初始化", 0)
            return
        self._upload_text_adapter.upload(title, content, sourceKey, toLocal, toCloud)

    @Slot(str, str, str, bool, bool)
    def uploadTextFromFile(
        self, title: str, filePath: str, sourceKey: str, toLocal: bool, toCloud: bool
    ) -> None:
        """从文件路径保存文本到本地（云端上传已移除，toCloud 参数保留兼容）。"""
        if not self._upload_text_adapter:
            self.uploadResult.emit(False, "上传功能未初始化", 0)
            return
        self._upload_text_adapter.upload_from_file(
            title, filePath, sourceKey, toLocal, toCloud
        )

    @Slot(bool)
    def handleStartStatus(self, status: bool) -> None:
        if isinstance(status, bool):
            self._typing_adapter.handleStartStatus(status)

    @Slot(result=bool)
    def isStart(self) -> bool:
        return _clean_bool(self._typing_adapter.is_started)

    @Slot(result=bool)
    def isReadOnly(self) -> bool:
        return _clean_bool(self._typing_adapter.text_read_only)

    @Slot(result=int)
    def getCursorPos(self) -> int:
        return clean_cursor_position(self._typing_adapter.cursor_position)

    @Slot(int)
    def setCursorPos(self, newPos: int):
        cleaned = clean_cursor_position(newPos)
        self._typing_adapter.setCursorPosition(cleaned)
        self.cursorPosChanged.emit(cleaned)

    @Slot(result="QVariantList")
    def getScoreTextOptions(self) -> list[dict[str, str]]:
        # ADR-722：回包非 list 不冒充，深拷贝断别名。
        return _deep_copy_list(self._typing_adapter.get_score_text_options())

    @Slot(str, result=bool)
    def isScoreTextItemEnabled(self, key: str) -> bool:
        return is_valid_identity_text(key, _MAX_IDENTITY_CHARS) and _clean_bool(
            self._typing_adapter.is_score_text_item_enabled(key)
        )

    @Slot(str, bool)
    def setScoreTextItemEnabled(self, key: str, enabled: bool) -> None:
        if not is_valid_identity_text(key, _MAX_IDENTITY_CHARS) or not isinstance(
            enabled, bool
        ):
            self.scoreTextConfigChanged.emit()
            return
        self._typing_adapter.set_score_text_item_enabled(key, enabled)
        self.scoreTextConfigChanged.emit()

    @Property(int, notify=scoreTextConfigChanged)
    def scoreTextSlowCharsLimit(self) -> int:
        return clamp_integral(
            self._typing_adapter.get_score_text_slow_chars_limit(), 1, 10, 10
        )

    @Slot(int)
    def setScoreTextSlowCharsLimit(self, limit: int) -> None:
        # ADR-722：只认整数并钳 config 值域 [1, 10]，毒化不派发、
        # 发 changed 回滚控件。
        cleaned = clamp_integral(limit, 1, 10, -1)
        if cleaned < 0:
            self.scoreTextConfigChanged.emit()
            return
        self._typing_adapter.set_score_text_slow_chars_limit(cleaned)
        self.scoreTextConfigChanged.emit()

    @Slot(result=bool)
    def copyScoreMessage(self) -> bool:
        # ADR-639：回复制结果，QML 据此决定成功/失败通知，不再假成功。
        return self._copy_text_to_clipboard(self._build_current_score_plain_text())

    @Slot()
    @Slot(int)
    @Slot(int, str)
    @Slot(int, str, "QVariantMap")
    def loadWeakChars(self, n=10, sortMode="error_rate", weights=None):
        self._char_stats_adapter.loadWeakChars(
            n=n,
            sort_mode=sortMode,
            # ADR-717：空 dict 归一为 None（既有契约），其余原样
            # 交 Adapter 清洗/拒绝，不再用真值把 [] 悄悄吞掉。
            weights=None if weights is None or weights == {} else weights,
        )

    @Slot(result="QVariantMap")
    def getWeakPracticeParams(self) -> dict:
        """读取已持久化的薄弱字练习生成参数（Phase 5-part5，见 ADR-124；种子见 ADR-125）。

        无配置时返回与 QML 默认值一致的 10 / 5 / 20 / -1（种子 -1
        表示每次随机）；QML 生成器在 Component.onCompleted 时读回
        一次，之后参数变更经 setWeakPracticeParams 写回，不设属性
        通知——薄弱字页单实例，无跨实例同步需求。
        """
        runtime_config = getattr(self._text_adapter, "runtime_config", None)
        weak_practice = getattr(runtime_config, "weak_practice", None)
        if weak_practice is None:
            return {
                "charCount": 10,
                "repetitionsPerChar": 5,
                "lineLength": 20,
                "seed": -1,
                "weightedRepetitions": False,
            }
        # ADR-722：config 毒化不回 QML——计数钳 config 值域、
        # seed 归一（负数/毒化回 -1 随机）、加权只认真 bool。
        seed = _integral_value(getattr(weak_practice, "seed", -1))
        return {
            "charCount": clamp_integral(
                getattr(weak_practice, "char_count", 10), 1, 50, 10
            ),
            "repetitionsPerChar": clamp_integral(
                getattr(weak_practice, "repetitions_per_char", 5), 1, 20, 5
            ),
            "lineLength": clamp_integral(
                getattr(weak_practice, "line_length", 20), 5, 100, 20
            ),
            "seed": -1 if seed is None or seed < 0 else min(seed, 2**63 - 1),
            "weightedRepetitions": getattr(weak_practice, "weighted_repetitions", False)
            is True,
        }

    @Slot(int, int, int)
    @Slot(int, int, int, int)
    @Slot(int, int, int, int, bool)
    def setWeakPracticeParams(
        self,
        charCount: int,
        repetitionsPerChar: int,
        lineLength: int,
        seed: int | None = None,
        weighted_repetitions: bool | None = None,
    ) -> None:
        """持久化薄弱字练习生成参数（Phase 5-part5，见 ADR-124；种子见 ADR-125；加权见 ADR-128）。

        越界值由 RuntimeConfig 钳制；与现值相等时不写盘。三参
        调用（旧 QML / 旧测试）保持现种子不变；四参调用同时写回
        种子（-1 为每次随机，>= 0 为固定种子）；五参调用同时写回
        加权遍数开关（未传时保持现值）。
        """
        runtime_config = getattr(self._text_adapter, "runtime_config", None)
        if runtime_config is None:
            return
        # ADR-722：计数只认整数并钳 config 值域，seed/加权形状
        # 毒化整动作拒绝——不驻留、不落盘（config 侧钳制是第二道）。
        char_count = clamp_integral(charCount, 1, 50, -1)
        repetitions = clamp_integral(repetitionsPerChar, 1, 20, -1)
        line_length = clamp_integral(lineLength, 5, 100, -1)
        if min(char_count, repetitions, line_length) < 0:
            return
        kwargs: dict = {
            "char_count": char_count,
            "repetitions_per_char": repetitions,
            "line_length": line_length,
        }
        if seed is not None:
            seed_value = _integral_value(seed)
            if seed_value is None:
                return
            kwargs["seed"] = -1 if seed_value < 0 else min(seed_value, 2**63 - 1)
        if weighted_repetitions is not None:
            if not isinstance(weighted_repetitions, bool):
                return
            kwargs["weighted_repetitions"] = weighted_repetitions
        runtime_config.update_weak_practice_config(**kwargs)

    @Slot()
    @Slot(int)
    @Slot(int, str)
    @Slot(int, str, "QVariantMap")
    @Slot(int, str, "QVariantMap", int)
    @Slot(int, str, "QVariantMap", int, int)
    @Slot(int, str, "QVariantMap", int, int, int)
    @Slot(int, str, "QVariantMap", int, int, int, bool)
    def generateWeakPractice(
        self,
        n=10,
        sortMode="error_rate",
        weights=None,
        repetitions=5,
        lineLength=20,
        seed=None,
        weighted_repetitions=False,
    ):
        # 种子边界翻译（Phase 5-part6，见 ADR-125）：QML 以 -1 表示
        # “每次随机”，后端链路（Adapter / Worker / UseCase / 服务）以
        # None 表示随机；负值一律归一为 None，>= 0 原样透传为固定种子。
        # 加权遍数（Phase 5-part9，见 ADR-128）：QML 开关直传，缺省
        # False（等遍数），与旧六参调用兼容。
        resolved_seed = (
            seed
            if isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0
            else None
        )
        self._char_stats_adapter.generateWeakPractice(
            n=n,
            sort_mode=sortMode,
            weights=None if weights is None or weights == {} else weights,
            repetitions=repetitions,
            line_length=lineLength,
            seed=resolved_seed,
            # ADR-717：只认 True / 1（既有 1/0 契约），"false"
            # 等真值字符串不再误开加权。
            weighted_repetitions=(
                weighted_repetitions is True
                or (type(weighted_repetitions) is int and weighted_repetitions == 1)
            ),
        )

    @Slot(result=bool)
    @Slot(bool, result=bool)
    def exportCharStatsSnapshot(self, delta: bool = False) -> bool:
        """打开保存对话框，导出字符统计快照（Phase 7-part1，见 ADR-135）。

        对话框样式与 openTextFileDialog / openFontFileDialog 一致：
        用户取消时不调用 Adapter、不发信号。增量导出即推进同步水位。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("快照 JSON (*.json)")
        dialog.setWindowTitle("导出字符统计快照")
        dialog.selectFile("char-stats-snapshot.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsSnapshotTo(files[0], delta)
                return True
        return False

    @Slot(str)
    @Slot(str, bool)
    def exportCharStatsSnapshotTo(self, path: str, delta: bool = False) -> None:
        """不经对话框导出快照到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportSnapshot(path, delta)

    @Slot(result=bool)
    @Slot(bool, result=bool)
    def importCharStatsSnapshot(self, dry_run: bool = False) -> bool:
        """打开文件对话框，导入字符统计快照（Phase 7-part1，见 ADR-135）。

        dry_run 为真时只干跑预览、不写盘；用户取消时不调用 Adapter。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        ADR-862 对话框可多选（至多 20 份，与拖放/粘贴/命令行
        批量口径一致）：只选一份走原单份路（状态行文案逐字
        不变），多选走适配层 importSnapshots 批量预览/合并、
        逐份结果进导入卡状态行。恢复对话框仍单选——整表
        替换语义一份即全量，多选无意义。ADR-867 过滤器认
        压缩包：包内快照展开后同口径（封顶 20），包内无
        快照发 charStatsSyncImportFailed 明说并返回 True
        （失败信号清 busy，ADR-459 口径），不静默。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)
        dialog.setNameFilter(
            "快照 JSON (*.json *.json.gz *.json.bz2 *.json.xz *.json.Z *.json.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"
        )
        dialog.setWindowTitle("导入字符统计快照")
        if dialog.exec() and dialog.selectedFiles():
            files = self._dialog_import_paths(dialog.selectedFiles(), "snapshot")
            if len(files) == 1:
                self.importCharStatsSnapshotFrom(files[0], dry_run)
                return True
            if files:
                self._char_stats_adapter.importSnapshots(files, dry_run)
                return True
            self.charStatsSyncImportFailed.emit("压缩包里没有可导入的快照文件")
            return True
        return False

    @Slot(str)
    @Slot(str, bool)
    def importCharStatsSnapshotFrom(self, path: str, dry_run: bool = False) -> None:
        """不经对话框从指定路径导入快照（供测试与程序化调用）。"""
        self._char_stats_adapter.importSnapshot(path, dry_run)

    @Slot(result=bool)
    def restoreCharStatsSnapshot(self) -> bool:
        """打开文件对话框，预览恢复（Phase 7-part3，见 ADR-137）。

        对话框只选文件、不恢复：选中后走预览，删除清单经
        charStatsSyncRestorePreviewed 发给 QML 确认对话框，用户确认
        后 QML 再调 restoreCharStatsSnapshotFrom 真正恢复。用户取消
        时不调用 Adapter、不发信号。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setNameFilter("快照 JSON (*.json)")
        dialog.setWindowTitle("恢复字符统计快照")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.previewRestoreCharStatsSnapshotFrom(files[0])
                return True
        return False

    @Slot(str)
    def previewRestoreCharStatsSnapshotFrom(self, path: str) -> None:
        """不经对话框预览指定路径快照的恢复删除清单（供测试与程序化调用）。"""
        self._char_stats_adapter.previewRestoreSnapshot(path)

    @Slot(str)
    @Slot(str, str)
    def restoreCharStatsSnapshotFrom(self, path: str, backup_path: str = "") -> None:
        """不经对话框从指定路径恢复快照（供测试与程序化调用）。

        backup_path 非空时先写恢复前备份，备份失败则取消恢复；
        为空表示调用方显式放弃备份。QML 确认路径恒传备份路径。
        """
        self._char_stats_adapter.restoreSnapshot(path, backup_path)

    @Slot()
    @Slot(int)
    @Slot(int, int)
    def buildCharStatsReport(self, top_n: int = 10, min_count: int = 5) -> None:
        """生成本地学习分析报告（Phase 8-part2，见 ADR-140）。

        直通 CharStatsAdapter.buildReport：只读聚合，不写盘、不改库；
        结果经 charStatsReportLoaded 发给 QML，失败经
        charStatsReportFailed。参数缺省与 CLI report 子命令一致
        （top_n=10，min_count=5）。
        """
        self._char_stats_adapter.buildReport(top_n, min_count)

    @Slot(result=bool)
    @Slot(int, result=bool)
    @Slot(int, int, result=bool)
    def exportCharStatsReport(self, top_n: int = 10, min_count: int = 5) -> bool:
        """打开保存对话框，导出学习分析报告（Phase 8-part4，见 ADR-151）。

        对话框样式与 exportCharStatsSnapshot 一致：用户取消时不调用
        Adapter、不发信号。导出参数取调用方传入的面板值，与本次
        查看用的参数同一口径；不改库、不推进快照水位。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("报告 JSON (*.json)")
        dialog.setWindowTitle("导出学习分析报告")
        dialog.selectFile("char-stats-report.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsReportTo(files[0], top_n, min_count)
                return True
        return False

    @Slot(str)
    @Slot(str, int)
    @Slot(str, int, int)
    def exportCharStatsReportTo(
        self, path: str, top_n: int = 10, min_count: int = 5
    ) -> None:
        """不经对话框导出学习报告到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportReport(path, top_n, min_count)

    @Slot()
    @Slot(int)
    @Slot(int, str)
    def buildCharStatsDailyTrend(self, days: int = 30, end_day: str = "") -> None:
        """生成最近 days 天的按日趋势（Phase 9-part2，见 ADR-154）。

        直通 CharStatsAdapter.buildDailyTrend：只读聚合，不写盘、
        不改库；结果经 charStatsDailyTrendLoaded 发给 QML，失败经
        charStatsDailyTrendFailed。缺省 30 天，与 QML 参数面板
        的缺省值一致。Phase 14-part2（见 ADR-171）起接受显式
        截止日 end_day：空串即今天，非空须为 YYYY-MM-DD，非法
        发 failed 信号；单参调用语义与既往完全一致。
        """
        self._char_stats_adapter.buildDailyTrend(days, end_day)

    @Slot()
    @Slot(str, int, int)
    def buildCharStatsDailyRanking(
        self, day: str = "", top_n: int = 10, min_count: int = 5
    ) -> None:
        """生成某日的单字榜单（Phase 9-part3，见 ADR-155）。

        直通 CharStatsAdapter.buildDailyCharRanking：只读聚合，不写盘、
        不改库；结果经 charStatsDailyRankingLoaded 发给 QML，失败经
        charStatsDailyRankingFailed。day 为空串即今天，与 QML 卡片
        （今日榜单 + 榜单字数 / 最低次数 SpinBox）的缺省调用一致；
        参数缺省与 CLI daily-ranking 子命令一致（top_n=10 /
        min_count=5）。
        """
        self._char_stats_adapter.buildDailyCharRanking(day, top_n, min_count)

    @Slot(result=bool)
    @Slot(int, result=bool)
    @Slot(int, str, result=bool)
    def exportCharStatsDailyTrend(self, days: int = 30, end_day: str = "") -> bool:
        """打开保存对话框，导出按日趋势（Phase 9-part4，见 ADR-156）。

        对话框样式与 exportCharStatsReport 一致：用户取消时不调用
        Adapter、不发信号。导出参数取调用方传入的面板值，与本次
        查看用的天数同一口径；不改库、不推进快照水位。Phase
        14-part2（见 ADR-171）起接受显式截止日 end_day：空串即
        今天，非空须为 YYYY-MM-DD，非法发 exportFailed 信号。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("趋势 JSON (*.json)")
        dialog.setWindowTitle("导出按日趋势")
        dialog.selectFile("char-stats-daily-trend.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyTrendTo(files[0], days, end_day)
                return True
        return False

    @Slot(str)
    @Slot(str, int)
    @Slot(str, int, str)
    def exportCharStatsDailyTrendTo(
        self, path: str, days: int = 30, end_day: str = ""
    ) -> None:
        """不经对话框导出按日趋势到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyTrend(path, days, end_day)

    @Slot(result=bool)
    @Slot(str, int, int, result=bool)
    def exportCharStatsDailyRanking(
        self, day: str = "", top_n: int = 10, min_count: int = 5
    ) -> bool:
        """打开保存对话框，导出按日单字榜单（Phase 9-part4，见 ADR-156）。

        对话框样式与 exportCharStatsReport 一致：用户取消时不调用
        Adapter、不发信号。day 为空串即今天，与 QML 今日榜单卡片
        的调用一致；导出参数取面板值，与本次查看同一口径；不改库、
        不推进快照水位。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("榜单 JSON (*.json)")
        dialog.setWindowTitle("导出按日单字榜单")
        dialog.selectFile("char-stats-daily-ranking.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyRankingTo(files[0], day, top_n, min_count)
                return True
        return False

    @Slot(str)
    @Slot(str, str, int, int)
    def exportCharStatsDailyRankingTo(
        self, path: str, day: str = "", top_n: int = 10, min_count: int = 5
    ) -> None:
        """不经对话框导出按日单字榜单到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyCharRanking(path, day, top_n, min_count)

    @Slot(result=bool)
    @Slot(int, result=bool)
    def exportCharStatsDailyDetail(self, days: int = 30) -> bool:
        """打开保存对话框，导出按日明细（Phase 11-part2，见 ADR-163）。

        对话框样式与 exportCharStatsDailyTrend 一致：用户取消时不调用
        Adapter、不发信号。导出参数取调用方传入的面板天数，与按日
        趋势卡片的“最近 N 天”同一口径；不改库、不推进任何水位、
        不记回执。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("按日明细 JSON (*.json)")
        dialog.setWindowTitle("导出按日明细")
        dialog.selectFile("char-stats-daily-detail.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyDetailTo(files[0], days)
                return True
        return False

    @Slot(str)
    @Slot(str, int)
    def exportCharStatsDailyDetailTo(self, path: str, days: int = 30) -> None:
        """不经对话框导出按日明细到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyDetail(path, days)

    @Slot(result=bool)
    @Slot(int, result=bool)
    def exportCharStatsDailyDetailGuarded(self, days: int = 30) -> bool:
        """打开保存对话框，守卫导出按日明细（Phase 12-part2，见 ADR-166）。

        对话框样式与 exportCharStatsDailyDetail 一致：用户取消时不调用
        Adapter、不发信号。被账本拒绝时不写文件，QML 收到 blocked
        信号后在卡片内提示重叠区间，用户点“仍要导出”放行时走
        exportCharStatsDailyDetailGuardedTo（不再弹一次对话框）。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("按日明细 JSON (*.json)")
        dialog.setWindowTitle("守卫导出按日明细")
        dialog.selectFile("char-stats-daily-detail.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyDetailGuardedTo(files[0], days)
                return True
        return False

    @Slot(str)
    @Slot(str, int)
    @Slot(str, int, bool)
    def exportCharStatsDailyDetailGuardedTo(
        self, path: str, days: int = 30, allow_overlap: bool = False
    ) -> None:
        """不经对话框守卫导出按日明细到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyDetailGuarded(path, days, allow_overlap)

    @Slot()
    def loadCharStatsDailyImportReceipts(self) -> None:
        """直通 Adapter 只读查看按日明细导入回执（Phase 16-part1，见 ADR-175）。

        无对话框、无写盘：QML 点“查看导入回执”即调本槽，
        结果经 charStatsDailyImportReceiptsLoaded / Failed 回到 QML。
        """
        self._char_stats_adapter.loadDailyImportReceipts()

    @Slot(result=bool)
    def exportCharStatsDailyImportReceipts(self) -> bool:
        """打开保存对话框，导出按日明细导入回执（Phase 17-part1，见 ADR-177）。

        对话框样式与 exportCharStatsDailyExportLedger 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即回执审计视图
        （receipt_supported / entries，每行含完整指纹），与查看同口径；
        导出只读，不记账、不改库。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("回执 JSON (*.json)")
        dialog.setWindowTitle("导出导入回执")
        dialog.selectFile("char-stats-daily-import-receipts.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyImportReceiptsTo(files[0])
                return True
        return False

    @Slot(str)
    def exportCharStatsDailyImportReceiptsTo(self, path: str) -> None:
        """不经对话框导出按日明细导入回执到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyImportReceipts(path)

    @Slot()
    def loadCharStatsDailyExportLedger(self) -> None:
        """直通 Adapter 只读查看导出区间账本（Phase 13-part1，见 ADR-168）。

        无对话框、无写盘：QML 点“查看导出区间账本”即调本槽，
        结果经 charStatsDailyExportLedgerLoaded / Failed 回到 QML。
        """
        self._char_stats_adapter.loadDailyExportLedger()

    @Slot(result=bool)
    def exportCharStatsDailyExportLedger(self) -> bool:
        """打开保存对话框，导出区间账本（Phase 15-part1，见 ADR-173）。

        对话框样式与 exportCharStatsDailyTrend 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即账本审计视图
        （ledger_supported / entries，每行含完整指纹），与 CLI
        daily-export-ledger 同口径；导出只读，不记账、不改库。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("账本 JSON (*.json)")
        dialog.setWindowTitle("导出区间账本")
        dialog.selectFile("char-stats-daily-export-ledger.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyExportLedgerTo(files[0])
                return True
        return False

    @Slot(str)
    def exportCharStatsDailyExportLedgerTo(self, path: str) -> None:
        """不经对话框导出区间账本到指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyExportLedger(path)

    @Slot(result=bool)
    def previewCharStatsDailyDetailImport(self) -> bool:
        """打开文件对话框，预览按日明细导入（Phase 11-part2，见 ADR-163）。

        对话框只选文件、不导入：选中后走预览，合并报告经
        charStatsDailyDetailImportPreviewed 发给 QML 确认对话框，
        用户确认后 QML 再调 importCharStatsDailyDetailImportFrom
        真实合并。用户取消时不调用 Adapter、不发信号。注意与
        恢复入口的区别：加法合并没有减法逆操作，确认对话框必须
        明示“导入后无法撤销”；导错后的补救是恢复卡（导入前先
        导出本机明细作备份，再用按日明细恢复写回该区间，见
        ADR-184）。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setNameFilter("按日明细 JSON (*.json)")
        dialog.setWindowTitle("预览按日明细导入")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.previewCharStatsDailyDetailImportFrom(files[0])
                return True
        return False

    @Slot(str)
    def previewCharStatsDailyDetailImportFrom(self, path: str) -> None:
        """不经对话框预览指定路径按日明细的导入报告（供测试与程序化调用）。"""
        self._char_stats_adapter.previewDailyDetailImport(path)

    @Slot(str)
    def importCharStatsDailyDetailImportFrom(self, path: str) -> None:
        """不经对话框从指定路径导入按日明细（供测试与程序化调用）。

        只由 QML 确认对话框在用户确认后调用；直接调本槽而不先
        预览的调用方须自担“加法不可撤销”的风险。
        """
        self._char_stats_adapter.importDailyDetail(path)

    @Slot(result=bool)
    def restoreCharStatsDailyDetail(self) -> bool:
        """打开文件对话框，预览按日明细恢复（Phase 21-part1，见 ADR-184）。

        对话框只选文件、不恢复：选中后走预览，区间与行数经
        charStatsDailyDetailRestorePreviewed 发给 QML 确认对话框，
        用户确认后 QML 再调 restoreCharStatsDailyDetailFrom 真正
        恢复。用户取消时不调用 Adapter、不发信号。注意与快照恢复
        的区别：按日恢复不写恢复前备份——恢复的输入文件本身就是
        导入前导出的备份，恢复前如需留档应先用传输卡导出当前区间。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setNameFilter("按日明细 JSON (*.json)")
        dialog.setWindowTitle("预览按日明细恢复")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.previewRestoreCharStatsDailyDetailFrom(files[0])
                return True
        return False

    @Slot(str)
    def previewRestoreCharStatsDailyDetailFrom(self, path: str) -> None:
        """不经对话框预览指定路径按日明细的恢复区间与行数（供测试与程序化调用）。"""
        self._char_stats_adapter.previewDailyDetailRestore(path)

    @Slot(str)
    def restoreCharStatsDailyDetailFrom(self, path: str) -> None:
        """不经对话框从指定路径恢复按日明细（供测试与程序化调用）。

        只由 QML 确认对话框在用户确认后调用；直接调本槽而不先
        预览的调用方须自担“区间替换会删行”的风险。
        """
        self._char_stats_adapter.restoreDailyDetail(path)

    @Slot(str, str)
    def previewCharStatsDailyDetailDelete(self, start_day: str, end_day: str) -> None:
        """预览指定闭区间的按日明细删除（供 QML 与程序化调用，
        Phase 24-part2，见 ADR-191）。

        只算区间内本机现有行数与有记录的天，不写盘；结果经
        charStatsDailyDetailDeletePreviewed 发给 QML 确认对话框，
        用户确认后 QML 再调 deleteCharStatsDailyDetailFrom 真正
        删除。日期为空或格式非法时 Adapter 发 deleteFailed，
        QML 状态行展示失败原因，不弹确认对话框。
        """
        self._char_stats_adapter.previewDailyDetailDelete(start_day, end_day)

    @Slot(str, str)
    def loadCharStatsDailyRangeSummary(self, start_day: str, end_day: str) -> None:
        """查看指定闭区间的按日明细区间汇总（供 QML 与程序化调用，
        Phase 25-part2，见 ADR-194）。

        只读聚合，与 CLI daily-summary 同口径：先 flush 再读日表，
        会话内未落库的当日击键也计入；不写库、不记账、不记回执。
        结果经 charStatsDailyRangeSummaryLoaded / Failed 回到 QML；
        日仓缺失时仍发 loaded（零汇总），不是失败。
        """
        self._char_stats_adapter.loadDailyRangeSummary(start_day, end_day)

    @Slot(str, str, result=bool)
    def exportCharStatsDailyRangeSummary(self, start_day: str, end_day: str) -> bool:
        """打开保存对话框，导出指定闭区间的按日明细区间汇总
        （Phase 26-part1，见 ADR-196）。

        对话框样式与 exportCharStatsDailyExportLedger 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即汇总 dict（与 CLI
        daily-summary --out 同口径，导出时重新经 Service 先 flush
        再聚合，不是上次查看的缓存）；导出只读，不写库、不记账、
        不记回执。结果经 charStatsDailyRangeSummaryExported /
        ExportFailed 回到 QML，失败不清空已展示的汇总。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("汇总 JSON (*.json)")
        dialog.setWindowTitle("导出区间汇总")
        dialog.selectFile("char-stats-daily-range-summary.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyRangeSummaryTo(start_day, end_day, files[0])
                return True
        return False

    @Slot(str, str, str)
    def exportCharStatsDailyRangeSummaryTo(
        self, start_day: str, end_day: str, path: str
    ) -> None:
        """不经对话框导出指定闭区间的按日明细区间汇总到指定路径
        （供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyRangeSummary(start_day, end_day, path)

    @Slot(str, str)
    @Slot(str, str, int, int)
    def loadCharStatsDailyRangeRanking(
        self,
        start_day: str,
        end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """查看指定闭区间的按日明细区间单字榜单（供 QML 与程序化调用，
        Phase 27-part2，见 ADR-199）。

        只读聚合，与 CLI daily-range-ranking 同口径：先 flush 再读日表，
        会话内未落库的当日击键也计入；不写库、不记账、不记回执。
        结果经 charStatsDailyRangeRankingLoaded / Failed 回到 QML；
        日仓缺失时仍发 loaded（空榜），不是失败。
        """
        self._char_stats_adapter.loadDailyRangeRanking(
            start_day, end_day, top_n, min_count
        )

    @Slot(str, str, result=bool)
    @Slot(str, str, int, int, result=bool)
    def exportCharStatsDailyRangeRanking(
        self,
        start_day: str,
        end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> bool:
        """打开保存对话框，导出指定闭区间的按日明细区间单字榜单
        （Phase 27-part2，见 ADR-199）。

        对话框样式与 exportCharStatsDailyRangeSummary 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即完整榜单 dict（与 CLI
        daily-range-ranking --out 同口径，导出时重新经 Service 先 flush
        再聚合，不是上次查看的缓存）；导出只读，不写库、不记账、
        不记回执。结果经 charStatsDailyRangeRankingExported /
        ExportFailed 回到 QML，失败不清空已展示的榜单。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("榜单 JSON (*.json)")
        dialog.setWindowTitle("导出区间单字榜单")
        dialog.selectFile("char-stats-daily-range-ranking.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyRangeRankingTo(
                    start_day, end_day, files[0], top_n, min_count
                )
                return True
        return False

    @Slot(str, str, str)
    @Slot(str, str, str, int, int)
    def exportCharStatsDailyRangeRankingTo(
        self,
        start_day: str,
        end_day: str,
        path: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """不经对话框导出指定闭区间的按日明细区间单字榜单到指定路径
        （供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyRangeRanking(
            start_day, end_day, path, top_n, min_count
        )

    @Slot(str, str, str, str)
    @Slot(str, str, str, str, int, int)
    def loadCharStatsDailyRangeComparison(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """查看基准区间与对比区间的按日明细双区间对比（供 QML 与
        程序化调用，Phase 28-part2，见 ADR-202）。

        只读聚合，与 CLI daily-range-comparison 同口径：先 flush
        再读日表，会话内未落库的当日击键也计入；不写库、不记账、
        不记回执。结果经 charStatsDailyRangeComparisonLoaded /
        Failed 回到 QML；日仓缺失时仍发 loaded（空对比），不是失败。
        """
        self._char_stats_adapter.loadDailyRangeComparison(
            base_start_day,
            base_end_day,
            compare_start_day,
            compare_end_day,
            top_n,
            min_count,
        )

    @Slot(str, str, str, str, result=bool)
    @Slot(str, str, str, str, int, int, result=bool)
    def exportCharStatsDailyRangeComparison(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> bool:
        """打开保存对话框，导出基准区间与对比区间的按日明细双区间
        对比（Phase 28-part2，见 ADR-202）。

        对话框样式与 exportCharStatsDailyRangeRanking 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即完整对比 dict（与 CLI
        daily-range-comparison --out 同口径，导出时重新经 Service 先 flush
        再聚合，不是上次查看的缓存）；导出只读，不写库、不记账、
        不记回执。结果经 charStatsDailyRangeComparisonExported /
        ExportFailed 回到 QML，失败不清空已展示的对比。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("对比 JSON (*.json)")
        dialog.setWindowTitle("导出区间对比")
        dialog.selectFile("char-stats-daily-range-comparison.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyRangeComparisonTo(
                    base_start_day,
                    base_end_day,
                    compare_start_day,
                    compare_end_day,
                    files[0],
                    top_n,
                    min_count,
                )
                return True
        return False

    @Slot(str, str, str, str, str)
    @Slot(str, str, str, str, str, int, int)
    def exportCharStatsDailyRangeComparisonTo(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        path: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> None:
        """不经对话框导出基准区间与对比区间的按日明细双区间对比到
        指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyRangeComparison(
            base_start_day,
            base_end_day,
            compare_start_day,
            compare_end_day,
            path,
            top_n,
            min_count,
        )

    @Slot(str, str, str)
    def loadCharStatsDailyCharHistory(
        self,
        char: str,
        start_day: str,
        end_day: str,
    ) -> None:
        """查看某字在 [start_day, end_day] 的逐日轨迹（供 QML 与
        程序化调用，Phase 29-part2，见 ADR-205）。

        只读聚合，与 CLI daily-char-history 同口径：先 flush
        再读日表，会话内未落库的当日击键也计入；不写库、不记账、
        不记回执。结果经 charStatsDailyCharHistoryLoaded /
        Failed 回到 QML；日仓缺失时仍发 loaded（空轨迹），不是失败。
        轨迹不设 min_count 门槛，练 1 次的字也有轨迹。
        """
        self._char_stats_adapter.loadDailyCharHistory(
            char,
            start_day,
            end_day,
        )

    @Slot(str, str, str, result=bool)
    def exportCharStatsDailyCharHistory(
        self,
        char: str,
        start_day: str,
        end_day: str,
    ) -> bool:
        """打开保存对话框，导出某字在 [start_day, end_day] 的逐日
        轨迹（Phase 29-part2，见 ADR-205）。

        对话框样式与 exportCharStatsDailyRangeComparison 一致：用户取消时
        不调用 Adapter、不发信号。导出文件即完整轨迹 dict（与 CLI
        daily-char-history --out 同口径，导出时重新经 Service 先 flush
        再聚合，不是上次查看的缓存）；导出只读，不写库、不记账、
        不记回执。结果经 charStatsDailyCharHistoryExported /
        ExportFailed 回到 QML，失败不清空已展示的轨迹。
        自 ADR-459（I15a）起返回 bool：选中文件派发即 True，取消 / 未选即 False，QML 据此决定 busy 标志由信号清还是立即清。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("json")
        dialog.setNameFilter("单字轨迹 JSON (*.json)")
        dialog.setWindowTitle("导出单字历史轨迹")
        dialog.selectFile("char-stats-daily-char-history.json")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.exportCharStatsDailyCharHistoryTo(
                    char,
                    start_day,
                    end_day,
                    files[0],
                )
                return True
        return False

    @Slot(str, str, str, str)
    def exportCharStatsDailyCharHistoryTo(
        self,
        char: str,
        start_day: str,
        end_day: str,
        path: str,
    ) -> None:
        """不经对话框导出某字在 [start_day, end_day] 的逐日轨迹到
        指定路径（供测试与程序化调用）。"""
        self._char_stats_adapter.exportDailyCharHistory(
            char,
            start_day,
            end_day,
            path,
        )

    @Slot(str, str)
    def deleteCharStatsDailyDetailFrom(self, start_day: str, end_day: str) -> None:
        """删除指定闭区间的按日明细日行（供 QML 与程序化调用）。

        只由 QML 确认对话框在用户确认后调用；直接调本槽而不先
        预览的调用方须自担“区间日行被删、只能靠事先备份经恢复
        卡写回”的风险。回执与账本一律不动。
        """
        self._char_stats_adapter.deleteDailyDetail(start_day, end_day)

    @Slot("QVariantMap")
    def queueTextSession(self, request: dict) -> None:
        """按来源意图转发分片载文请求，避免 QML 携带具体 slot 名。"""
        # ADR-722：容器不 str() 垃圾化、来源只认枚举、失败文案
        # 不回显未校验输入（十万字来源不再整串 emit）。
        if not isinstance(request, dict):
            self.textLoadFailed.emit("载文请求参数无效")
            return
        source = request.get("source", "")
        identifier = request.get("identifier", "")
        raw_index = _integral_value(request.get("segmentIndex", 1))
        # segmentIndex=0 归一为 1（既有语义），负数/毒化拒绝。
        segment_index = (
            clamp_integral(raw_index, 1, MAX_QT_INT, 1)
            if raw_index is not None and raw_index >= 0
            else None
        )
        segment_size = _positive_int(request.get("segmentSize", 0))
        if (
            source not in ("local", "trainer")
            or not is_valid_identity_text(identifier, _MAX_IDENTITY_CHARS)
            or segment_index is None
            or segment_size is None
        ):
            self.textLoadFailed.emit("载文请求参数无效")
            return
        if source == "local":
            self.loadLocalArticleSegment(identifier, segment_index, segment_size)
        else:
            self.loadTrainerSegment(identifier, segment_index, segment_size)

    @Slot(str, str, str, int, int, int, int, str)
    def loadFederatedEntrySegment(
        self,
        authority: str,
        entryId: str,
        revisionId: str,
        segmentIndex: int,
        segmentSize: int,
        totalChars: int,
        sourceSegmentSize: int,
        title: str,
    ) -> None:
        """从联邦聚合的指定 authority 加载 OTT 文本分段。

        同步主线程构建会话 + 直发 textLoaded，镜像本地文库链路
        （loadLocalArticleSegment）：不再跨线程创建/传递会话对象，
        规避共享 httpx client 并发使用导致的 double free（2026-08-14 实测闪退）。
        """
        # ADR-722：全参数先校验再清状态/派发——身份整串拒绝、
        # 段号/段大小正 int 钳 Qt 界、标题展示截断；非法走既有
        # 失败信号且不写状态（segmentSize=None 不再会话构建后裸崩）。
        index = _positive_int(segmentIndex)
        slice_size = _positive_int(segmentSize)
        total_chars = _nonnegative_int(totalChars)
        source_size = _nonnegative_int(sourceSegmentSize)
        if (
            not is_valid_identity_text(authority, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(entryId, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(revisionId, 128)
            or index is None
            or slice_size is None
            or total_chars is None
            or source_size is None
        ):
            self.textLoadFailed.emit("联邦文本分段参数无效")
            return
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)

        if not self._registry_adapter or not self._text_adapter:
            # ADR-636：无适配器回失败信号，否则载文 busy 永久停留
            # （ADR-632 更新检查同款）。
            self.textLoadFailed.emit("联邦文本源不可用")
            return

        federation = getattr(self._registry_adapter, "_federation", None)
        if federation is None:
            self.textLoadFailed.emit("联邦文本源未配置")
            return

        # 与 loadLocalArticleSegment 一致：先退出旧分片、清理来源、准备会话
        if self._typing_adapter.is_slice_mode():
            self.exitSliceMode()
        self._clear_wenlai_active()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._typing_adapter.prepare_for_text_load()
        self._clear_text_id()

        from src.backend.models.dto.text_session import TextKind

        adapter = _FederationSegmentAdapter(federation, authority)
        provider = self._make_ott_segment_provider(
            adapter,
            entryId,
            revisionId,
            total_chars,
            source_size or slice_size or 1000,
        )
        built = self._text_adapter.buildProviderTextSession(
            provider=provider,
            kind=TextKind.OTT,
            identifier=f"{entryId}@{revisionId}",
            title=title,
            version=revisionId,
            slice_size=slice_size,
            start_slice=index,
            source_key="ott",
        )
        if not isinstance(built, (tuple, list)) or len(built) != 2 or built[0] is None:
            self.textLoadFailed.emit("无法加载联邦文本分段")
            return
        usecase, result = built
        parts = _segment_result_parts(result)
        if parts is None:
            self.textLoadFailed.emit("无法加载联邦文本分段")
            return
        content, result_index, result_total = parts
        self._text_adapter.attachTextSession(usecase, slice_size)

        # —— 会话状态（原 _on_ott_segment_session_started 主体，同步执行）——
        title_label = (
            f"{title} {result_index}/{result_total}"
            if title and result_total > 1
            else f"{result_index}/{result_total}"
            if result_total > 1
            else title
        )
        criteria = clean_pending_slice_params(self._coordinator.pending_slice_params)
        self._typing_adapter.setTextTitle(title_label)
        self.windowTitleChanged.emit()
        self._coordinator._cache_current_content(content)
        self._coordinator.source_slice_backend = "ott"
        self._coordinator.source_slice_segment_size = slice_size
        self._coordinator.source_slice_title = title
        self._coordinator._visited_slices.clear()
        progress_id = f"{authority}:{entryId}@{revisionId}"
        self._progress_key_override = _compute_progress_key("ott", progress_id)
        self._typing_adapter.setup_sourced_slice_mode(
            result_index,
            result_total,
            slice_size=slice_size,
            on_fail_action=criteria["on_fail_action"],
            key_stroke_min=criteria["key_stroke_min"],
            speed_min=criteria["speed_min"],
            accuracy_min=criteria["accuracy_min"],
            pass_count_min=criteria["pass_count_min"],
            reset_counts=True,
            auto_decrease_enabled=criteria["auto_decrease_enabled"],
            key_stroke_decrease=criteria["key_stroke_decrease"],
            speed_decrease=criteria["speed_decrease"],
            accuracy_decrease=criteria["accuracy_decrease"],
        )
        self._restore_pending_progress()
        self._update_progress_current_slice()
        self.sliceModeChanged.emit()
        self.textLoaded.emit(prepare_typing_text(content), -1, title_label)

    @Slot(str, str, str, str, "QVariantMap")
    def loadFederatedInlineEntry(
        self,
        authority: str,
        entryId: str,
        revisionId: str,
        title: str,
        sliceOptions: dict | None = None,
    ) -> None:
        """从联邦聚合加载 inline 内容（规则/脚本/桥接源，快照优先）。

        同步主线程读取快照/拉取内容 + 直发 textLoaded，镜像 loadFullText
        链路：不再经 worker 线程 + textContentLoaded 间接回传（规避信号丢失
        导致的"一直加载动画"与跨线程对象生命周期问题）。

        ``sliceOptions``（可选）：``slice_size`` > 0 时按用户分片设置本地切分
        （镜像 custom 的 setupSliceMode），进度键固定
        ``ott:{authority}:{entry_id}@{revision_id}``；空/缺省为全文载入。
        """
        # ADR-722：身份/选项先校验再派发——sliceOptions 非 dict、
        # 段大小/起始片毒化、restored_progress 非 str 整动作拒绝，
        # 不 prepare、不写状态，失败走既有 textLoadFailed。
        if sliceOptions is None:
            opts: dict = {}
        elif isinstance(sliceOptions, dict):
            opts = sliceOptions
        else:
            self.textLoadFailed.emit("联邦条目参数无效")
            return
        slice_size = _nonnegative_int(opts.get("slice_size", 0))
        start_slice = _integral_value(opts.get("start_slice", 1))
        restored_progress = opts.get("restored_progress", "")
        if (
            not is_valid_identity_text(authority, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(entryId, _MAX_IDENTITY_CHARS)
            or not is_valid_identity_text(revisionId, 128)
            or slice_size is None
            or start_slice is None
            or not isinstance(restored_progress, str)
        ):
            self.textLoadFailed.emit("联邦条目参数无效")
            return
        start_slice = clamp_integral(start_slice, 1, MAX_QT_INT, 1)
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)

        if not self._registry_adapter:
            # ADR-636：无适配器回失败信号，清载文 busy（同上）。
            self.textLoadFailed.emit("联邦文本源不可用")
            return
        federation = getattr(self._registry_adapter, "_federation", None)
        if federation is None:
            self.textLoadFailed.emit("联邦文本源未配置")
            return

        try:
            if self._registry_adapter.catalog is not None:
                detail = self._registry_adapter.catalog.load_entry(authority, entryId)
            else:
                detail = federation.get_entry(authority, entryId)
        except Exception as e:
            self.textLoadFailed.emit(
                f"加载联邦条目失败: {GlobalExceptionHandler.handle(e)}"
            )
            return
        # ADR-722：detail 非 dict / content 非 str 不裸崩、不
        # prepare，先发失败信号（正文只认 str 不设上限）。
        if not isinstance(detail, dict):
            self.textLoadFailed.emit("无法加载条目")
            return
        content = detail.get("content", "")
        if not isinstance(content, str) or not content:
            self.textLoadFailed.emit("条目无内容")
            return

        display_title = (
            title
            or clean_bounded_text(detail.get("title", ""), _MAX_TITLE_CHARS)
            or "联邦文本"
        )

        if slice_size > 0:
            # 分片路径：inline 内容本地切分。criteria 由 QML 经 setSliceCriteria
            # 写入 pending_slice_params（与 segmented 路径同一通道）；
            # 原值透传 setupSliceMode，由其经 clean_pending_slice_params
            # 清洗后驻留/派发。
            if self._typing_adapter.is_slice_mode():
                self.exitSliceMode()
            self._clear_wenlai_active()
            self._clear_local_article_active()
            self._clear_trainer_active()
            self._typing_adapter.prepare_for_text_load()
            self._clear_text_id()
            progress_id = f"{authority}:{entryId}@{revisionId}"
            self._progress_key_override = _compute_progress_key("ott", progress_id)
            pending = self._coordinator.pending_slice_params
            p = pending if isinstance(pending, dict) else {}
            self.setupSliceMode(
                content,
                slice_size,
                start_slice,
                p.get("key_stroke_min", 0.0),
                p.get("speed_min", 0),
                p.get("accuracy_min", 0),
                p.get("pass_count_min", 1),
                p.get("on_fail_action", "none"),
                p.get("auto_decrease_enabled", False),
                p.get("key_stroke_decrease", 0.0),
                p.get("speed_decrease", 0),
                p.get("accuracy_decrease", 0),
                restored_progress,
                display_title,
            )
            return

        # 全文路径：与 loadFullText 一致，主线程同步建立会话 + 直发 textLoaded
        if self._typing_adapter.is_slice_mode():
            self.exitSliceMode()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._typing_adapter.prepare_for_text_load()
        self._clear_text_id()
        self._typing_adapter.setup_custom_session("federated")
        self._typing_adapter.setTextTitle(display_title)
        self.windowTitleChanged.emit()
        self.textLoaded.emit(prepare_typing_text(content), -1, display_title)

    def _submit_to_thread_pool(self, fn, on_result, on_error) -> None:
        """将 callable 提交到后台线程池执行，结果回调到主线程。

        Bridge 自持的线程池助手（原 LeaderboardAdapter.submit_to_thread_pool
        已随 typetype-server 耦合移除，ADR-013）。
        """
        from ..workers.base_worker import BaseWorker, start_worker
        from PySide6.QtCore import QThreadPool

        worker = BaseWorker(task=fn, error_prefix="操作失败")
        worker.signals.succeeded.connect(on_result)
        worker.signals.failed.connect(on_error)
        start_worker(QThreadPool.globalInstance(), worker)

    def _make_ott_segment_provider(
        self,
        adapter,
        entry_id: str,
        revision_id: str,
        total_chars: int,
        source_segment_size: int,
    ) -> "TextSegmentProvider | None":
        """创建 OttSegmentProvider 实例。

        工厂由 container.py 装配注入（`ott_segment_provider_factory`）；
        未注入时返回 None，调用方按“无法加载”处理——Bridge 不再直引
        Integration 实现类（ADR-483），旧的懒加载兜底随之删除。
        """
        factory = self._ott_segment_provider_factory
        if factory is None:
            return None
        return factory.create(
            adapter,
            entry_id,
            revision_id,
            total_chars,
            source_segment_size,
        )

    def loadOttCurrentSessionSegment(self, index: int) -> None:
        """异步加载当前 OTT session 的指定 segment。"""
        # ADR-722：片号先校验再派发 worker，毒化走既有失败信号。
        cleaned = _positive_int(index)
        if cleaned is None:
            self.textLoadFailed.emit("OTT 文本分段参数无效")
            return
        self._submit_to_thread_pool(
            fn=lambda: self._text_adapter.get_text_session_segment(cleaned),
            on_result=self._on_ott_current_session_segment_loaded,
            on_error=lambda msg: self.textLoadFailed.emit(
                clean_bounded_text(msg, _MAX_TITLE_CHARS) or "无法加载 OTT 文本分段"
            ),
        )

    def _on_ott_current_session_segment_loaded(self, result) -> None:
        parts = _segment_result_parts(result)
        if parts is None:
            self.textLoadFailed.emit("无法加载 OTT 文本分段")
            return
        content, index, total = parts
        title = (
            clean_bounded_text(self._coordinator.source_slice_title, _MAX_TITLE_CHARS)
            or "OTT"
        )
        title_label = f"{title} {index}/{total}"
        self._typing_adapter.setTextTitle(title_label)
        self.windowTitleChanged.emit()
        self._coordinator._cache_current_content(content)
        self._typing_adapter.reset_slice_pass_count(index)
        self._typing_adapter.set_slice_index(index)
        self._typing_adapter.restore_slice_metrics(index)
        self._typing_adapter.set_session_slice_size(
            _clean_int(self._coordinator.source_slice_segment_size)
        )
        self.sliceModeChanged.emit()
        self.textLoaded.emit(prepare_typing_text(content), -1, title_label)
        self._update_progress_current_slice()

    @Slot()
    def loadLocalArticles(self) -> None:
        """加载本地长文目录。"""
        if self._local_article_adapter:
            self._local_article_adapter.loadLocalArticles()
        else:  # ADR-634: 无适配器回失败，不冒充空库
            self.localArticlesLoadFailed.emit("本地长文不可用")

    @Slot(str)
    def loadLocalArticlePreview(self, article_id: str) -> None:
        """异步加载本地文章全文供预览。"""
        if self._local_article_adapter:
            self._local_article_adapter.loadLocalArticlePreview(article_id)
        else:
            self.localArticlePreviewFailed.emit("本地长文不可用")

    @Slot(str)
    def deleteLocalArticle(self, article_id: str) -> None:
        """删除本地长文。"""
        if self._local_article_adapter:
            self._local_article_adapter.deleteArticle(article_id)
        else:
            self.localArticleDeleted.emit(False, "本地长文不可用")

    @Slot(str, str)
    def renameLocalArticle(self, article_id: str, new_title: str) -> None:
        """重命名本地长文。"""
        if self._local_article_adapter:
            self._local_article_adapter.renameArticle(article_id, new_title)
        else:
            self.localArticleRenamed.emit(False, "本地长文不可用")

    @Slot(str, int, int)
    def loadLocalArticleSegment(
        self,
        articleId: str,
        segmentIndex: int,
        segmentSize: int,
    ) -> None:
        """加载本地长文片段。"""
        if not self._local_article_adapter:
            self.localArticleSegmentLoadFailed.emit("本地长文不可用")
            return
        if not _valid_segment_args(articleId, segmentIndex, segmentSize):
            self.localArticleSegmentLoadFailed.emit("加载本地长文片段失败：参数无效")
            return

        # 入口页已通过 prepareSliceProgressRestore 设置了待恢复进度，使用保存的分片索引
        if isinstance(self._pending_restored_progress, dict):
            # ADR-699：进度数值不可信，字符串/NaN 直比会抛错
            # （同 _apply_slice_setup 的 ADR-698 口径）
            saved_slice = clamp_integral(
                self._pending_restored_progress.get("current_slice", 1),
                0,
                MAX_QT_INT,
                0,
            )
            saved_total = clamp_integral(
                self._pending_restored_progress.get("total_slices", 0),
                0,
                MAX_QT_INT,
                0,
            )
            if 1 <= saved_slice <= saved_total:
                segmentIndex = saved_slice

        self._coordinator.prepare_for_local_article_load(self)
        self._coordinator.begin_request("local", articleId, segmentIndex, segmentSize)

        request = self._coordinator.active_request
        if request is None:
            return
        # ADR-722：pending getter 回拷贝，pop 消费走赋值回写
        # （setter 清洗），full_shuffle 只认真 bool。
        pending = self._coordinator.pending_slice_params
        pending = dict(pending) if isinstance(pending, dict) else {}
        full_shuffle = pending.pop("full_shuffle", False) is True
        self._coordinator.pending_slice_params = pending
        saved_progress = (
            self._pending_restored_progress
            if isinstance(self._pending_restored_progress, dict)
            else None
        )
        shuffle_seed = None
        if full_shuffle:
            shuffle_seed = sanitize_shuffle_seed(
                saved_progress.get("shuffle_seed") if saved_progress else None
            )
            if shuffle_seed is None:
                import random

                shuffle_seed = random.randint(0, 2**31 - 1)

        def build_session() -> tuple[str, Any, Any, str, int | None]:
            file_path = self._local_article_adapter.resolve_article_path(articleId)
            if not file_path:
                return "legacy", None, None, "", None

            try:
                from pathlib import Path

                stat = Path(file_path).stat()
                title = clean_bounded_text(
                    self._local_article_adapter.get_article_title(articleId),
                    _MAX_TITLE_CHARS,
                )
                from src.backend.models.dto.text_session import TextKind

                built = self._text_adapter.buildFileTextSession(
                    file_path=file_path,
                    kind=TextKind.LOCAL_ARTICLE,
                    identifier=articleId,
                    title=title,
                    version=f"{stat.st_size}:{stat.st_mtime}",
                    slice_size=segmentSize,
                    start_slice=segmentIndex,
                )
                if built is None:
                    return "failed", None, None, "", None
                usecase, result = built
                if shuffle_seed is not None:
                    usecase = usecase.shuffle_all_virtual(shuffle_seed)
                    result = usecase.get_segment(segmentIndex, segmentSize)
                return "file", usecase, result, title, shuffle_seed
            except OSError:
                raise

        self._submit_to_thread_pool(
            build_session,
            lambda built: self._on_local_file_session_built(
                request, articleId, segmentSize, built
            ),
            lambda message: self._on_local_file_session_failed(request, message),
        )

    def _on_local_file_session_built(
        self,
        request: TextSessionRequest,
        article_id: str,
        segment_size: int,
        built: tuple[str, Any, Any, str, int | None],
    ) -> None:
        """仅将仍属于当前意图的后台文件会话挂接到打字状态。"""
        if not self._coordinator.is_active_request(request):
            return
        if not isinstance(built, (tuple, list)) or len(built) != 5:
            self._coordinator.fail_request()
            self.textLoadFailed.emit("无法加载本地长文")
            return
        mode, usecase, result, title, shuffle_seed = built
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)
        shuffle_seed = sanitize_shuffle_seed(shuffle_seed)
        if mode == "legacy":
            self._typing_adapter.setup_local_article_session()
            self._coordinator.source_slice_backend = None
            self._coordinator.source_slice_article_id = article_id
            self._coordinator._visited_slices.clear()
            self._coordinator.source_slice_segment_size = segment_size
            self._local_article_adapter.loadLocalArticleSegment(
                article_id,
                request.segment_index,
                segment_size,
            )
            return
        if mode != "file" or usecase is None or result is None:
            self._coordinator.fail_request()
            self.textLoadFailed.emit("无法加载本地长文")
            return

        saved_progress = (
            self._pending_restored_progress
            if isinstance(self._pending_restored_progress, dict)
            else None
        )
        if shuffle_seed is not None:
            self._current_shuffle_seed = shuffle_seed
            if saved_progress:
                saved_progress["shuffle_seed"] = shuffle_seed
            self._progress_key_override = _compute_progress_key(
                "local_article", article_id
            )

        parts = _segment_result_parts(result)
        if parts is None:
            self._coordinator.fail_request()
            self.textLoadFailed.emit("无法加载本地长文")
            return
        content, result_index, result_total = parts
        self._text_adapter.attachTextSession(usecase, segment_size)
        criteria = clean_pending_slice_params(self._coordinator.pending_slice_params)
        title_label = title
        if result_total > 1:
            title_label = (
                f"{title} {result_index}/{result_total}"
                if title
                else f"{result_index}/{result_total}"
            )
        self._typing_adapter.setTextTitle(title_label)
        self.windowTitleChanged.emit()
        self._coordinator._cache_current_content(content)
        self._coordinator.source_slice_backend = "local_article"
        self._coordinator.source_slice_article_id = article_id
        self._coordinator.source_slice_segment_size = segment_size
        self._coordinator._visited_slices.clear()
        self._typing_adapter.setup_sourced_slice_mode(
            result_index,
            result_total,
            slice_size=segment_size,
            on_fail_action=criteria["on_fail_action"],
            key_stroke_min=criteria["key_stroke_min"],
            speed_min=criteria["speed_min"],
            accuracy_min=criteria["accuracy_min"],
            pass_count_min=criteria["pass_count_min"],
            reset_counts=True,
            auto_decrease_enabled=criteria["auto_decrease_enabled"],
            key_stroke_decrease=criteria["key_stroke_decrease"],
            speed_decrease=criteria["speed_decrease"],
            accuracy_decrease=criteria["accuracy_decrease"],
        )
        self._pending_restored_progress = saved_progress
        self._restore_pending_progress()
        self._update_progress_current_slice()
        self.sliceModeChanged.emit()
        self.textLoaded.emit(prepare_typing_text(content), -1, title_label)
        self._coordinator.complete_request()

    def _on_local_file_session_failed(
        self, request: TextSessionRequest, message: str
    ) -> None:
        if not self._coordinator.is_active_request(request):
            return
        self._coordinator.fail_request()
        self._pending_restored_progress = None
        self.localArticleSegmentLoadFailed.emit(
            clean_bounded_text(message, _MAX_TITLE_CHARS) or "加载本地长文片段失败"
        )

    @Slot()
    def loadTrainers(self) -> None:
        """加载练单器词库目录。"""
        if self._trainer_adapter:
            self._trainer_adapter.loadTrainers()
        else:  # ADR-634: 无适配器回失败，不冒充空词库
            self.trainersLoadFailed.emit("练单器不可用")

    @Slot(str)
    def loadTrainerPreview(self, trainer_id: str) -> None:
        """异步加载练单器词库原始文本供预览。"""
        if self._trainer_adapter:
            self._trainer_adapter.loadTrainerPreview(trainer_id)
        else:
            self.trainerPreviewFailed.emit("练单器不可用")

    @Slot(str, int, int)
    def loadTrainerSegment(
        self,
        trainerId: str,
        segmentIndex: int,
        groupSize: int,
    ) -> None:
        """加载练单器指定分组。"""
        if not self._trainer_adapter:
            self.trainerSegmentLoadFailed.emit("练单器不可用")
            return
        if not _valid_segment_args(trainerId, segmentIndex, groupSize):
            self.trainerSegmentLoadFailed.emit("加载练单器段落失败：参数无效")
            return

        # 入口页已通过 prepareSliceProgressRestore 设置了待恢复进度，使用保存的分片索引
        if isinstance(self._pending_restored_progress, dict):
            # ADR-699：进度数值不可信，字符串/NaN 直比会抛错
            # （同 _apply_slice_setup 的 ADR-698 口径）
            saved_slice = clamp_integral(
                self._pending_restored_progress.get("current_slice", 1),
                0,
                MAX_QT_INT,
                0,
            )
            saved_total = clamp_integral(
                self._pending_restored_progress.get("total_slices", 0),
                0,
                MAX_QT_INT,
                0,
            )
            if 1 <= saved_slice <= saved_total:
                segmentIndex = saved_slice

        self._prepare_for_trainer_load()
        self._coordinator.begin_request("trainer", trainerId, segmentIndex, groupSize)
        self._coordinator.source_slice_trainer_id = trainerId
        self._coordinator.source_slice_group_size = groupSize
        self._coordinator._visited_slices.clear()

        # 全文乱序 seed 管理：恢复进度时用保存的 seed，否则生成新 seed
        pending = self._coordinator.pending_slice_params
        full_shuffle = isinstance(pending, dict) and pending.get("full_shuffle") is True
        seed = None
        if full_shuffle:
            import random

            saved_seed = None
            if isinstance(self._pending_restored_progress, dict):
                saved_seed = sanitize_shuffle_seed(
                    self._pending_restored_progress.get("shuffle_seed")
                )
            if saved_seed is not None:
                seed = saved_seed
            else:
                seed = random.randint(0, 2**31 - 1)
            self._current_shuffle_seed = seed

        self._trainer_adapter.loadTrainerSegment(
            trainerId,
            segmentIndex,
            groupSize,
            full_shuffle=full_shuffle,
            seed=seed,
        )

    @Slot()
    def loadCurrentTrainerSegment(self) -> None:
        if not self._trainer_adapter:
            self.trainerSegmentLoadFailed.emit("练单器不可用")
            return
        if self._trainer_adapter.trainer_loading:
            return
        if self._coordinator.source_slice_backend != "trainer":
            self._prepare_for_trainer_load()
        self._coordinator.begin_request(
            "trainer",
            self._coordinator.source_slice_trainer_id,
            self._typing_adapter.slice_index,
            self._coordinator.source_slice_group_size,
        )
        self._trainer_adapter.loadCurrentTrainerSegment()

    @Slot()
    def loadNextTrainerSegment(self) -> None:
        if not self._trainer_adapter:
            self.trainerSegmentLoadFailed.emit("练单器不可用")
            return
        if self._trainer_adapter.trainer_loading:
            return
        if self._coordinator.source_slice_backend != "trainer":
            self._prepare_for_trainer_load()
        current = self._typing_adapter.slice_index
        total = self._typing_adapter.slice_total
        next_index = (current % total) + 1 if total > 0 else 1
        self._coordinator.begin_request(
            "trainer",
            self._coordinator.source_slice_trainer_id,
            next_index,
            self._coordinator.source_slice_group_size,
        )
        self._trainer_adapter.loadNextTrainerSegment()

    @Slot()
    def loadPreviousTrainerSegment(self) -> None:
        if not self._trainer_adapter:
            self.trainerSegmentLoadFailed.emit("练单器不可用")
            return
        if self._trainer_adapter.trainer_loading:
            return
        if self._coordinator.source_slice_backend != "trainer":
            self._prepare_for_trainer_load()
        self._coordinator.begin_request(
            "trainer",
            self._coordinator.source_slice_trainer_id,
            max(1, self._typing_adapter.slice_index - 1),
            self._coordinator.source_slice_group_size,
        )
        self._trainer_adapter.loadPreviousTrainerSegment()

    @Slot()
    def shuffleCurrentTrainerGroup(self) -> None:
        if not self._trainer_adapter:
            self.trainerSegmentLoadFailed.emit("练单器不可用")
            return
        if self._trainer_adapter.trainer_loading:
            return
        if self._coordinator.source_slice_backend != "trainer":
            self._prepare_for_trainer_load()
        self._trainer_adapter.shuffleCurrentTrainerGroup()

    def _prepare_for_trainer_load(self) -> None:
        self._coordinator.prepare_for_trainer_load(self)

    # ADR-635：无字提示适配器回失败信号——否则刷新标志永久停留
    # （按钮禁用+转圈）、下拉显示未生效方案、导入像没点过（ADR-630
    # 错误行已承接三路失败，缺的只是无适配器时发信号）。
    @Slot()
    def loadZitiSchemes(self) -> None:
        if self._ziti_adapter:
            self._ziti_adapter.loadSchemes()
        else:
            self.zitiSchemesLoadFailed.emit("字提示不可用")

    @Slot(str)
    def loadZitiScheme(self, name: str) -> None:
        if self._ziti_adapter:
            self._ziti_adapter.loadScheme(name)
        else:
            self.zitiSchemeLoadFailed.emit("字提示不可用")

    @Slot(str)
    def importZitiScheme(self, file_path: str) -> None:
        if self._ziti_adapter:
            self._ziti_adapter.importScheme(file_path)
        else:
            self.zitiSchemeImportFailed.emit("字提示不可用")

    @Slot()
    def openZitiFileDialog(self) -> None:
        """打开系统文件对话框导入字提示方案（对话框样式与快照导入一致）。"""
        if not self._ziti_adapter:
            # ADR-635：无适配器先报失败，不让用户选完文件才发现无事发生。
            self.zitiSchemeImportFailed.emit("字提示不可用")
            return
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setNameFilter("字提示方案 (*.txt)")
        dialog.setWindowTitle("导入字提示方案")
        if dialog.exec():
            files = dialog.selectedFiles()
            if files:
                self.importZitiScheme(files[0])

    @Slot(bool)
    def setZitiEnabled(self, enabled: bool) -> None:
        if self._ziti_adapter:
            self._ziti_adapter.setEnabled(enabled)
        else:
            # ADR-635：开关已在 QML 侧翻转，先发状态变更让其回滚到
            # 实际值（onZitiStateChanged 同步 checked），再报失败进错误行。
            self.zitiStateChanged.emit()
            self.zitiEnabledChangeFailed.emit("字提示不可用")

    @Slot(str, result=str)
    def getZitiHint(self, char: str) -> str:
        if not self._ziti_adapter or not isinstance(char, str):
            return ""
        return clean_bounded_text(self._ziti_adapter.get_hint(char), _MAX_TITLE_CHARS)

    @Slot()
    def requestShuffle(self) -> None:
        """乱序当前文本。

        将当前文本的所有字符随机打乱，重置打字状态。
        乱序后的文本不参与排行榜（text_id 清空）。

        分片模式下保持分片状态不变，仅乱序当前片内容。
        """
        if self._typing_adapter.is_slice_mode():
            self.shuffleCurrentSlice()
            return

        result = self._typing_adapter.shuffle_and_prepare()
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            return

        shuffled, title = result
        if not isinstance(shuffled, str) or not shuffled:
            return
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)
        self._clear_wenlai_active()
        self._clear_local_article_active()
        self._clear_trainer_active()
        # 清空 text_id：乱序内容与服务端不匹配，不提交成绩
        self._clear_text_id()
        # 设置会话状态机
        self._typing_adapter.setup_shuffle_session()
        # 发射 textLoaded 信号，QML 侧 applyLoadedText + handleLoadedText 重置打字状态
        self.textLoaded.emit(prepare_typing_text(shuffled), -1, title)

    @Slot(str, result=str)
    def shuffleText(self, text: str) -> str:
        """自定义文本乱序（ADR-689）：簇级乱序单点。

        QML 侧旧实现 ``split('')`` 按 UTF-16 码元打乱，连
        星平面字的代理对都拆散（孤立代理无法输入）；JS 无
        字素簇口径，统一走后端单点。
        """
        # ADR-722：非 str 不裸崩（正文只认 str 不设上限）。
        if not isinstance(text, str):
            return ""
        return shuffle_text_clusters(text)

    @Slot(str, result=bool)
    def copyToClipboard(self, text: str) -> bool:
        """复制文本到剪贴板，回是否真写进去了（ADR-639）。"""
        return self._copy_text_to_clipboard(text)

    def _copy_text_to_clipboard(self, text: str) -> bool:
        """写剪贴板并读回验证；空文/无应用/无剪贴板/读回不一致回 False。

        ADR-639：此前静默 no-op 且 QML 无条件报「已复制」——Wayland
        焦点不在本窗口时 setText 可能不落地，用户粘贴到旧内容还以为
        复制成功。自动回写（载文发文格式）失败只记日志，不打扰载文；
        显式复制动作由调用方据返回值报成功/失败。
        """
        # ADR-722：非 str 不派发（成绩/正文类 str 不设上限）。
        if not isinstance(text, str) or not text:
            return False
        from PySide6.QtGui import QGuiApplication

        if QGuiApplication.instance() is None:
            log_info("[Bridge] 剪贴板复制失败：无 GUI 应用实例")
            return False
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            log_info("[Bridge] 剪贴板复制失败：无可用剪贴板")
            return False
        clipboard.setText(text)
        if clipboard.text() != text:
            log_info("[Bridge] 剪贴板复制失败：读回内容不一致")
            return False
        return True

    # ==========================================
    # 载文模式
    # ==========================================

    @Property(bool, notify=sliceModeChanged)
    def sliceMode(self) -> bool:
        return _clean_bool(self._typing_adapter.is_slice_mode())

    @Property(int, notify=sliceModeChanged)
    def totalSliceCount(self) -> int:
        return _clean_int(self._typing_adapter.slice_total)

    @Property(int, notify=sliceModeChanged)
    def sliceIndex(self) -> int:
        return _clean_int(self._typing_adapter.slice_index)

    @Property(int, notify=sliceModeChanged)
    def slicePassCount(self) -> int:
        return _clean_int(self._typing_adapter.get_slice_pass_count())

    @Slot(str, str, str, str, str, int, int)
    def startFileTextSession(
        self,
        file_path: str,
        kind: str,
        identifier: str,
        title: str,
        version: str,
        slice_size: int,
        start_slice: int = 1,
    ) -> None:
        """统一文件型载文入口：通过 FileSegmentProvider 创建会话并加载第一段。"""
        from src.backend.models.dto.text_session import TextKind

        # ADR-717：slice_size/kind 毒化不再裸崩（Adapter 同口径
        # 校验其余身份字段），非法不先清会话状态。
        # ADR-722：身份字段在本层整串拒绝（路径 ≤4096、标识
        # ≤4096、版本 ≤128），段大小/起始片正 int 钳 Qt 界，
        # 标题展示截断——校验全在 prepare/派发之前。
        cleaned_size = _positive_int(slice_size)
        cleaned_start = _positive_int(start_slice)
        if (
            not is_valid_identity_text(file_path, _MAX_URL_CHARS)
            or not is_valid_identity_text(identifier, _MAX_URL_CHARS)
            or not is_valid_identity_text(version, 128)
            or cleaned_size is None
            or cleaned_start is None
        ):
            return
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)
        try:
            text_kind = TextKind(kind)
        except (ValueError, TypeError):
            return

        self._typing_adapter.prepare_for_text_load()
        self._coordinator.clear_text_id(self)
        result = self._text_adapter.startFileTextSession(
            file_path=file_path,
            kind=text_kind,
            identifier=identifier,
            title=title,
            version=version,
            slice_size=cleaned_size,
            start_slice=cleaned_start,
        )
        parts = _segment_result_parts(result)
        if parts is not None:
            content, index, total = parts
            label = title
            if total > 1:
                label = f"{title} {index}/{total}" if title else f"{index}/{total}"
            self.textLoaded.emit(prepare_typing_text(content), -1, label)

    @Slot(str, int, int, float, int, int, int, str, bool, float, int, int, str)
    @Slot(str, int, int, float, int, int, int, str, bool, float, int, int, str, str)
    def setupSliceMode(
        self,
        text: str,
        slice_size: int,
        start_slice: int,
        key_stroke_min: float,
        speed_min: int,
        accuracy_min: int,
        pass_count_min: int,
        on_fail_action: str,
        auto_decrease_enabled: bool = False,
        key_stroke_decrease: float = 0.0,
        speed_decrease: int = 0,
        accuracy_decrease: int = 0,
        restored_progress: str = "",
        title: str = "",
    ) -> None:
        """初始化载文模式：分片文本并加载第 start_slice 片。"""
        # ADR-717：slice_size/start_slice 毒化不再在 <= 比较裸崩。
        # ADR-722：正文只认 str 不设上限，段大小/起始片正 int
        # 钳 Qt 界，restored_progress 只认 str（JSON 正文不截断），
        # criteria 经 clean_pending_slice_params 清洗后才派发
        # typing，标题展示截断——全在写状态之前。
        cleaned_size = _positive_int(slice_size)
        cleaned_start = _positive_int(start_slice)
        if (
            not isinstance(text, str)
            or not text
            or cleaned_size is None
            or cleaned_start is None
            or not isinstance(restored_progress, str)
        ):
            return
        criteria = clean_pending_slice_params(
            {
                "key_stroke_min": key_stroke_min,
                "speed_min": speed_min,
                "accuracy_min": accuracy_min,
                "pass_count_min": pass_count_min,
                "on_fail_action": on_fail_action,
                "auto_decrease_enabled": auto_decrease_enabled,
                "key_stroke_decrease": key_stroke_decrease,
                "speed_decrease": speed_decrease,
                "accuracy_decrease": accuracy_decrease,
            }
        )
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)

        # 仅使用入口页显式传入的已恢复进度（不自动从存储恢复）
        progress_dict = None
        if restored_progress:
            try:
                # ADR-699：QML 传入的恢复 JSON 同经信封清洗，
                # 非 dict/毒化字段不直达 seed 复现与状态恢复
                progress_dict = sanitize_progress_entry(
                    bounded_json_loads(restored_progress)
                )
            except (json.JSONDecodeError, TypeError, ValueError):
                progress_dict = None

        # 保存乱序前的原文用于进度存储 key（全文乱序后 _slice_text 是乱序文本）
        self._progress_key_text = text

        # 全文乱序：恢复进度时用保存的 seed 复现同一排列，否则生成新 seed
        pending = self._coordinator.pending_slice_params
        if isinstance(pending, dict) and pending.get("full_shuffle") is True:
            import random

            seed = sanitize_shuffle_seed((progress_dict or {}).get("shuffle_seed"))
            if seed is None:
                seed = random.randint(0, 2**31 - 1)
            # ADR-689：簇级乱序单点。旧 list(text) 码点乱序在
            # setup_slice_mode 的 NFC 之前执行，NFD 组合符先被
            # 拆散、事后 NFC 救不回；无簇文本同 seed 排列不变，
            # 已保存的分片进度 seed 复现不受影响。
            text = shuffle_text_clusters(text, random.Random(seed))
            self._current_shuffle_seed = seed
            if progress_dict is not None:
                progress_dict["shuffle_seed"] = seed

        self._apply_slice_setup(
            text,
            cleaned_size,
            cleaned_start,
            criteria["key_stroke_min"],
            criteria["speed_min"],
            criteria["accuracy_min"],
            criteria["pass_count_min"],
            criteria["on_fail_action"],
            criteria["auto_decrease_enabled"],
            criteria["key_stroke_decrease"],
            criteria["speed_decrease"],
            criteria["accuracy_decrease"],
            progress_dict,
            title,
        )

    def _apply_slice_setup(
        self,
        text: str,
        slice_size: int,
        start_slice: int,
        key_stroke_min: float,
        speed_min: int,
        accuracy_min: int,
        pass_count_min: int,
        on_fail_action: str,
        auto_decrease_enabled: bool,
        key_stroke_decrease: float,
        speed_decrease: int,
        accuracy_decrease: int,
        restored_progress: dict | None,
        title: str = "",
    ) -> None:
        """实际执行分片设置（被 setupSliceMode 调用）。"""
        # ADR-722：直达调用同口径——先校验/清洗再派发 typing，
        # criteria 清洗后驻留 pending（update_pending_slice_params），
        # 标题经 coordinator property 展示截断。
        cleaned_size = _positive_int(slice_size)
        cleaned_start = _positive_int(start_slice)
        if (
            not isinstance(text, str)
            or not text
            or cleaned_size is None
            or cleaned_start is None
            or not (restored_progress is None or isinstance(restored_progress, dict))
        ):
            return
        criteria = clean_pending_slice_params(
            {
                "key_stroke_min": key_stroke_min,
                "speed_min": speed_min,
                "accuracy_min": accuracy_min,
                "pass_count_min": pass_count_min,
                "on_fail_action": on_fail_action,
                "auto_decrease_enabled": auto_decrease_enabled,
                "key_stroke_decrease": key_stroke_decrease,
                "speed_decrease": speed_decrease,
                "accuracy_decrease": accuracy_decrease,
            }
        )
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)

        # 保存进度时的指标（可能含降击值）由 restore_slice_progress 统一处理，
        # 这里仅推进起始片
        effective_start_slice = cleaned_start
        if restored_progress:
            # ADR-698：进度文件数值不可信，字符串/NaN 直比会抛错
            saved_slice = clamp_integral(
                restored_progress.get("current_slice", 1), 1, MAX_QT_INT, 1
            )
            saved_total = clamp_integral(
                restored_progress.get("total_slices", 0), 0, MAX_QT_INT, 0
            )
            if 1 < saved_slice <= saved_total:
                effective_start_slice = saved_slice

        # 用原始用户指标初始化 per-slice 列表（确保未访问片段保持原始值）
        total = clamp_integral(
            self._typing_adapter.setup_slice_mode(
                text=text,
                slice_size=cleaned_size,
                start_slice=effective_start_slice,
                key_stroke_min=criteria["key_stroke_min"],
                speed_min=criteria["speed_min"],
                accuracy_min=criteria["accuracy_min"],
                pass_count_min=criteria["pass_count_min"],
                on_fail_action=criteria["on_fail_action"],
                auto_decrease_enabled=criteria["auto_decrease_enabled"],
                key_stroke_decrease=criteria["key_stroke_decrease"],
                speed_decrease=criteria["speed_decrease"],
                accuracy_decrease=criteria["accuracy_decrease"],
            ),
            0,
            MAX_QT_INT,
            0,
        )

        # 文本型分片模式必须优先清空数据源型后端标记
        self._coordinator.source_slice_backend = None
        self._coordinator.source_slice_article_id = ""
        self._coordinator.source_slice_segment_size = 0
        self._coordinator.source_slice_trainer_id = ""
        self._coordinator.source_slice_group_size = 0
        self._coordinator.source_slice_title = title
        if title:
            self._typing_adapter.setTextTitle(title)
            self.windowTitleChanged.emit()

        if total <= 0:
            return

        # 恢复历史达标次数和指标配置（统一经 TypingAdapter 代理，
        # 禁止直读 SessionContext 私有状态）
        if restored_progress:
            self._typing_adapter.restore_slice_progress(restored_progress)

        # 同步参数到 pending_slice_params，使 loadNextSlice 使用相同的自动推进逻辑
        self._coordinator.update_pending_slice_params(
            {
                "key_stroke_min": criteria["key_stroke_min"],
                "speed_min": criteria["speed_min"],
                "accuracy_min": criteria["accuracy_min"],
                "pass_count_min": criteria["pass_count_min"],
                "on_fail_action": criteria["on_fail_action"],
                "auto_decrease_enabled": criteria["auto_decrease_enabled"],
                "key_stroke_decrease": criteria["key_stroke_decrease"],
                "speed_decrease": criteria["speed_decrease"],
                "accuracy_decrease": criteria["accuracy_decrease"],
            }
        )
        self._clear_wenlai_active()
        self._clear_local_article_active()
        self._clear_trainer_active()
        self._coordinator._visited_slices.clear()
        self.sliceModeChanged.emit()
        self._load_current_slice()

    def _load_current_slice(self) -> None:
        self._coordinator.load_current_slice(self)

    @Slot()
    def collectSliceResult(self) -> None:
        """收集当前片的 SessionStat 快照。"""
        stats = self._typing_adapter.get_last_slice_stats()
        log_info(
            f"[collectSliceResult] stats={stats is not None} "
            f"store={self._slice_progress_usecase is not None} "
            f"slice_mode={self._typing_adapter.is_slice_mode()} "
            f"backend={self._coordinator.source_slice_backend}"
        )
        if not isinstance(stats, dict) or not stats:
            return
        self._typing_adapter.collect_slice_result(stats)
        self.sliceStatusChanged.emit(
            clean_bounded_text(
                self._typing_adapter.get_slice_status(), _MAX_TITLE_CHARS
            )
        )
        self.sliceModeChanged.emit()

        if self._slice_progress_usecase and self._typing_adapter.is_slice_mode():
            snapshot = self._typing_adapter.get_slice_progress_snapshot()
            if isinstance(snapshot, dict) and snapshot:
                # source-based 路径（本地文库、练单器）始终使用后端标识作为进度 key，
                # 不受全文乱序影响。_progress_key_override 用于全文乱序本地文库路径
                # （source_slice_backend 为 None 但需要使用 local_article 前缀 key）。
                # text-based 路径：使用乱序前原文（如有）生成稳定的 key。
                slice_text = snapshot.get("slice_text")
                key = self._slice_progress_usecase.resolve_key(
                    backend=self._coordinator.source_slice_backend,
                    article_id=self._coordinator.source_slice_article_id,
                    trainer_id=self._coordinator.source_slice_trainer_id,
                    key_override=self._progress_key_override,
                    raw_text=self._progress_key_text
                    or (slice_text if isinstance(slice_text, str) else ""),
                )
                if not is_valid_identity_text(key, _MAX_URL_CHARS):
                    return
                pending = self._coordinator.pending_slice_params
                advance_mode = sanitize_advance_mode(
                    pending.get("advance_mode") if isinstance(pending, dict) else None
                )
                self._slice_progress_usecase.collect(
                    snapshot,
                    key=key,
                    title=clean_bounded_text(
                        self._typing_adapter.text_title, _MAX_TITLE_CHARS
                    ),
                    advance_mode=advance_mode or "sequential",
                    shuffle_seed=sanitize_shuffle_seed(self._current_shuffle_seed),
                )

    def _save_current_slice_if_needed(self) -> None:
        """段落切换前，若当前段有未保存的成绩则先保存。"""
        if self._typing_adapter.get_last_slice_stats():
            self.collectSliceResult()

    def _update_progress_current_slice(self) -> None:
        """片切换后，更新已保存进度的 current_slice 为当前正在打的片。"""
        if not self._slice_progress_usecase or not self._typing_adapter.is_slice_mode():
            return
        slice_text = self._typing_adapter.slice_text
        key = self._slice_progress_usecase.resolve_key(
            backend=self._coordinator.source_slice_backend,
            article_id=self._coordinator.source_slice_article_id,
            trainer_id=self._coordinator.source_slice_trainer_id,
            key_override=self._progress_key_override,
            raw_text=self._progress_key_text
            or (slice_text if isinstance(slice_text, str) else ""),
        )
        if not is_valid_identity_text(key, _MAX_URL_CHARS):
            return
        self._slice_progress_usecase.update_current_slice(
            key, _clean_int(self._typing_adapter.slice_index, 1, MAX_QT_INT, 1)
        )

    @Slot()
    def loadNextSlice(self) -> None:
        """载入下一片（无尽模式：最后一片后回到第一片）。"""
        self._save_current_slice_if_needed()
        self._coordinator.load_next_slice(self)
        self._update_progress_current_slice()

    @Slot()
    def loadRandomSlice(self) -> None:
        """手动载入一个随机片段（避开当前片）。"""
        if self._typing_adapter.is_slice_mode():
            self._save_current_slice_if_needed()
            self._coordinator.load_random_slice(self)
            self._update_progress_current_slice()

    @Slot()
    def loadPrevSlice(self) -> None:
        """载入上一片。"""
        self._save_current_slice_if_needed()
        self._coordinator.load_prev_slice(self)
        self._update_progress_current_slice()

    @Slot()
    def handleSliceRetype(self) -> None:
        """根据 on_fail_action 自动处理重打（含降击）。"""
        if self._typing_adapter.auto_decrease_enabled:
            self._typing_adapter.decrease_metrics_on_fail()
            self.sliceModeChanged.emit()
        self._coordinator.handle_slice_retype(self)

    @Slot()
    def handleSliceRetypeNoDecrease(self) -> None:
        """重打当前片，不触发降击（连达标未满场景）。"""
        self._coordinator.handle_slice_retype(self)

    @Slot(result=str)
    def checkSliceResult(self) -> str:
        """检查当前片结果：'fail'（未达标）/ 'pass'（达标但连达标未满）/ 'advance'（可推进）。"""
        result = self._typing_adapter.check_slice_result()
        return result if result in ("fail", "pass", "advance") else "fail"

    @Slot(result=str)
    def getOnFailAction(self) -> str:
        """返回当前未达标处理动作（供 QML 查询）。"""
        action = self._typing_adapter.on_fail_action
        return action if action in _ON_FAIL_ACTIONS else "none"

    def _find_progress(
        self, progressKey: str, title: str = ""
    ) -> tuple[dict | None, str]:
        """查找进度条目，返回 (entry, hash_key)。查找语义见
        SliceProgressUseCase.find（hash 直查 + 标题回退扫描）。"""
        # ADR-722：progressKey 身份整串拒绝、title 展示有界，
        # 毒化不派发 usecase（日志切片不再裸崩）。
        if not self._slice_progress_usecase:
            return None, ""
        if not is_valid_identity_text(progressKey, _MAX_URL_CHARS):
            return None, ""
        if not isinstance(title, str) or len(title) > _MAX_URL_CHARS:
            title = ""
        entry, hash_key = self._slice_progress_usecase.find(progressKey, title)
        if not isinstance(entry, dict):
            entry = None
        if not is_valid_identity_text(hash_key, _MAX_URL_CHARS):
            hash_key = ""
        return entry, hash_key

    @Slot(str, str, result=bool)
    def hasSliceProgress(self, progressKey: str, title: str = "") -> bool:
        """同步查询指定 key 是否有保存的分片进度。title 用于旧格式回退查找。"""
        entry, _ = self._find_progress(progressKey, title)
        return entry is not None

    @Slot(str, str, result=str)
    def getSliceProgressInfo(self, progressKey: str, title: str = "") -> str:
        """返回 JSON 格式的进度详情，供入口页弹窗展示。无进度时返回空字符串。"""
        raw_progress, _ = self._find_progress(progressKey, title)
        # ADR-699：展示面同经信封清洗，毒化片号/metrics 形状
        # 不在算术与 .get 处抛错
        progress = sanitize_progress_entry(raw_progress)
        if not progress:
            return ""
        metrics = progress["metrics"]
        saved_slice_idx = progress.get("current_slice", 1) - 1
        pass_counts = progress.get("slice_pass_counts", [])
        pending = self._coordinator.pending_slice_params
        advance_mode = sanitize_advance_mode(
            pending.get("advance_mode") if isinstance(pending, dict) else None
        )
        info = {
            "saved_slice": progress.get("current_slice", 1),
            "saved_total": progress.get("total_slices", 0),
            "saved_title": progress.get("text_title", ""),
            "slice_size": progress.get("slice_size", 0),
            "advance_mode": progress.get("advance_mode")
            or advance_mode
            or "sequential",
            "last_accessed": progress.get("last_accessed", ""),
            "current_pass_count": pass_counts[saved_slice_idx]
            if 0 <= saved_slice_idx < len(pass_counts)
            else 0,
            "saved_pass_count_min": metrics.get("pass_count_min", 1),
            "saved_ks": metrics.get("key_stroke_min", 0),
            "saved_spd": metrics.get("speed_min", 0),
            "saved_acc": metrics.get("accuracy_min", 0),
            "saved_onfail": metrics.get("on_fail_action", "retype"),
        }
        return json.dumps(info, ensure_ascii=False)

    @Slot(str, str, result=str)
    def getProgressKey(self, keyType: str, identifier: str) -> str:
        """统一的进度 key 生成入口（供 QML 调用）。"""
        # ADR-722：keyType 只认枚举；标识型 identifier 身份整串
        # 拒绝，custom_text 的 identifier 是正文（哈希入键，不截断）。
        if keyType not in ("local_article", "trainer", "ott", "custom_text"):
            return ""
        if keyType == "custom_text":
            if not isinstance(identifier, str):
                return ""
        elif not is_valid_identity_text(identifier, _MAX_IDENTITY_CHARS):
            return ""
        return _compute_progress_key(keyType, identifier)

    @Slot(result=str)
    def getRestoredSliceSettings(self) -> str:
        """返回已恢复进度的完整设置 JSON，供 _startWithCriteria 使用。

        包含 slice_size, advance_mode, full_shuffle, 以及各项达标指标。
        无待恢复进度时返回空 JSON 对象 "{}"。
        """
        if not isinstance(self._pending_restored_progress, dict):
            return "{}"
        if not self._pending_restored_progress:
            return "{}"
        p = sanitize_progress_entry(self._pending_restored_progress) or {}
        metrics = p.get("metrics", {})
        settings = {
            "slice_size": p.get("slice_size", 0),
            "advance_mode": p.get("advance_mode", "sequential"),
            "full_shuffle": sanitize_shuffle_seed(p.get("shuffle_seed")) is not None,
            # ADR-696：推断补 pass_count_min（全 0 + 连达标
            # 3 次 + 不重打是合法开达标，旧反推判关丢次数）
            "condition_on": infer_condition_on(metrics, on_fail_counts=True),
            "key_stroke_min": metrics.get("key_stroke_min", 0),
            "speed_min": metrics.get("speed_min", 0),
            "accuracy_min": metrics.get("accuracy_min", 0),
            "pass_count_min": metrics.get("pass_count_min", 1),
            "on_fail_action": metrics.get("on_fail_action", "none"),
            "auto_decrease_enabled": metrics.get("auto_decrease_enabled", False),
            "key_stroke_decrease": metrics.get("key_stroke_decrease", 0.0),
            "speed_decrease": metrics.get("speed_decrease", 0),
            "accuracy_decrease": metrics.get("accuracy_decrease", 0),
        }
        return json.dumps(settings, ensure_ascii=False)

    @Slot()
    def clearPendingRestore(self) -> None:
        """清除待恢复进度状态（非恢复流程开始时调用，防止旧数据残留）。"""
        self._pending_restored_progress = None

    @Slot(str, bool, str, result=str)
    def applySliceProgressRestore(
        self, progressKey: str, restore: bool, title: str = ""
    ) -> str:
        """处理入口页弹窗结果。

        restore=True 时返回保存的进度 JSON（供 setupSliceMode 使用），
        不删除进度——由 collectSliceResult 在用户完成一段后自然覆盖。
        restore=False 时删除进度并返回空字符串（用户主动放弃进度）。
        """
        # ADR-722：restore 只认真 bool——"false" 不再误触发删除；
        # progressKey 经 _find_progress 身份校验，日志只记有界片段。
        if not isinstance(restore, bool):
            return ""
        progress, actual_key = self._find_progress(progressKey, title)
        log_info(
            f"[applySliceProgressRestore] key={progressKey[:40] if isinstance(progressKey, str) else ''} restore={restore} "
            f"found={progress is not None} "
            f"title={clean_bounded_text(progress.get('text_title'), 64) if progress else None} "
            f"seed={sanitize_shuffle_seed(progress.get('shuffle_seed')) if progress else None}"
        )
        if restore:
            if progress:
                return json.dumps(_clean_json_value(progress), ensure_ascii=False)
            return ""
        else:
            if actual_key and self._slice_progress_usecase:
                self._slice_progress_usecase.delete_by_hash_key(actual_key)
            return ""

    @Slot(str, str)
    def prepareSliceProgressRestore(self, progressKey: str, title: str = "") -> None:
        """从存储读取进度并设置 _pending_restored_progress，供 loader 恢复。"""
        progress, _actual_key = self._find_progress(progressKey, title)
        log_info(
            f"[prepareSliceProgressRestore] key={progressKey[:40] if isinstance(progressKey, str) else ''} "
            f"found={progress is not None} "
            f"title={clean_bounded_text(progress.get('text_title'), 64) if progress else None} "
            f"seed={sanitize_shuffle_seed(progress.get('shuffle_seed')) if progress else None} "
            f"slice={clamp_integral(progress.get('current_slice'), 0, MAX_QT_INT, 0) if progress else None}/{clamp_integral(progress.get('total_slices'), 0, MAX_QT_INT, 0) if progress else None}"
        )
        if not progress:
            return
        # ADR-699：待恢复进度只存清洗后条目，下游 loader
        # 的片号比较/seed 复现面对的恒为合法值域；清洗失败
        # 不驻留毒化原条目。
        cleaned = sanitize_progress_entry(progress)
        if cleaned is None:
            return
        progress = cleaned
        self._pending_restored_progress = progress
        # 同时覆盖 pending_slice_params 中的指标为保存的值
        # （ADR-722：partial 经 update_pending_slice_params，
        # 不再别名 mutate getter 拷贝）。
        saved_metrics = progress.get("metrics", {})
        partial: dict = {}
        if isinstance(saved_metrics, dict):
            for key in (
                "key_stroke_min",
                "speed_min",
                "accuracy_min",
                "pass_count_min",
                "on_fail_action",
                "auto_decrease_enabled",
                "key_stroke_decrease",
                "speed_decrease",
                "accuracy_decrease",
            ):
                if key in saved_metrics:
                    partial[key] = saved_metrics[key]
        # 恢复 advance_mode 和 full_shuffle
        saved_advance = sanitize_advance_mode(progress.get("advance_mode"))
        if saved_advance:
            partial["advance_mode"] = saved_advance
        if sanitize_shuffle_seed(progress.get("shuffle_seed")) is not None:
            partial["full_shuffle"] = True
        if partial:
            self._coordinator.update_pending_slice_params(partial)

    def _cache_current_content(self, content: str) -> None:
        if isinstance(content, str):
            self._typing_adapter.set_current_slice_content(content)

    @Slot()
    def shuffleCurrentSlice(self) -> None:
        """乱序当前片并加载。"""
        self._coordinator.shuffle_current_slice(self)

    @Slot()
    def exitSliceMode(self) -> None:
        """退出载文模式，清理状态。"""
        self._progress_key_text = ""
        self._progress_key_override = ""
        self._current_shuffle_seed = None
        self._coordinator.exit_slice_mode(self)

    @Slot(float, int, int, int, str, str, bool, bool, float, int, int)
    def setSliceCriteria(
        self,
        keyStrokeMin: float,
        speedMin: int,
        accuracyMin: int,
        passCountMin: int,
        onFailAction: str,
        advanceMode: str = "sequential",
        fullShuffle: bool = False,
        autoDecreaseEnabled: bool = False,
        keyStrokeDecrease: float = 0.0,
        speedDecrease: int = 0,
        accuracyDecrease: int = 0,
    ) -> None:
        """设置自动推进与乱序参数。"""
        # ADR-722：criteria 经 clean_pending_slice_params 清洗后
        # 驻留 pending，毒化（NaN/容器/假 bool）不驻留。
        self._coordinator.pending_slice_params = clean_pending_slice_params(
            {
                "key_stroke_min": keyStrokeMin,
                "speed_min": speedMin,
                "accuracy_min": accuracyMin,
                "pass_count_min": passCountMin,
                "on_fail_action": onFailAction,
                "advance_mode": advanceMode,
                "full_shuffle": fullShuffle,
                "auto_decrease_enabled": autoDecreaseEnabled,
                "key_stroke_decrease": keyStrokeDecrease,
                "speed_decrease": speedDecrease,
                "accuracy_decrease": accuracyDecrease,
            }
        )

    @Slot(result="QVariantMap")
    def loadSliceMetricsPrefs(self) -> dict:
        # ADR-722：回包非 dict 不冒充，深拷贝断别名。
        if self._slice_metrics_prefs_usecase:
            return _deep_copy_dict(self._slice_metrics_prefs_usecase.load_prefs())
        return {}

    @Slot(float, int, int, int, str, bool, float, int, int, bool)
    def saveSliceMetricsPrefs(
        self,
        keyStrokeMin: float,
        speedMin: int,
        accuracyMin: int,
        passCountMin: int,
        onFailAction: str,
        autoDecreaseEnabled: bool,
        keyStrokeDecrease: float,
        speedDecrease: int,
        accuracyDecrease: int,
        conditionOn: bool = False,
    ) -> None:
        # ADR-722：校验在派发/落盘之前（与 usecase ADR-719 同
        # 口径），任一字段毒化整包拒绝不派发；计数钳值域。
        if not self._slice_metrics_prefs_usecase:
            return
        if (
            not is_finite_number(keyStrokeMin)
            or not is_finite_number(keyStrokeDecrease)
            or not isinstance(onFailAction, str)
            or onFailAction not in _ON_FAIL_ACTIONS
            or not isinstance(autoDecreaseEnabled, bool)
            or not isinstance(conditionOn, bool)
        ):
            return
        speed_min = clamp_integral(speedMin, 0, 1_000_000, -1)
        accuracy_min = clamp_integral(accuracyMin, 0, 1_000_000, -1)
        pass_count_min = clamp_integral(passCountMin, 1, 9999, -1)
        speed_decrease = clamp_integral(speedDecrease, 0, 1_000_000, -1)
        accuracy_decrease = clamp_integral(accuracyDecrease, 0, 1_000_000, -1)
        if (
            min(
                speed_min,
                accuracy_min,
                pass_count_min,
                speed_decrease,
                accuracy_decrease,
            )
            < 0
        ):
            return
        self._slice_metrics_prefs_usecase.save_prefs(
            key_stroke_min=keyStrokeMin,
            speed_min=speed_min,
            accuracy_min=accuracy_min,
            pass_count_min=pass_count_min,
            on_fail_action=onFailAction,
            auto_decrease_enabled=autoDecreaseEnabled,
            key_stroke_decrease=keyStrokeDecrease,
            speed_decrease=speed_decrease,
            accuracy_decrease=accuracy_decrease,
            condition_on=conditionOn,
        )

    @Slot(result=str)
    def getSliceStatus(self) -> str:
        """返回当前片进度摘要。"""
        return clean_bounded_text(
            self._typing_adapter.get_slice_status(), _MAX_TITLE_CHARS
        )

    @Slot(result=str)
    def getSliceCriteria(self) -> str:
        """返回当前达标条件文字（含降击后更新）。"""
        if self._typing_adapter.is_slice_mode():
            return clean_bounded_text(
                self._typing_adapter.get_slice_criteria_text(), _MAX_TITLE_CHARS
            )
        return ""

    @Slot(bool)
    def setPenalizedSpeedEnabled(self, enabled: bool) -> None:
        """更新错一罚五开关并持久化，立即同步当前会话的 speed 口径。"""
        # ADR-722：只认真 bool——"false"/容器不派发不落盘，
        # 发 changed 回滚控件（仿 ADR-718 ziti 口径）。
        if not isinstance(enabled, bool):
            self.penalizedSpeedChanged.emit()
            return
        if self.penalizedSpeedEnabled == enabled:
            return
        rc = getattr(self._text_adapter, "runtime_config", None)
        updater = getattr(rc, "update_typing_config", None)
        if updater is None:
            self.penalizedSpeedChanged.emit()
            return
        updater(penalized_speed_enabled=enabled)
        sync = getattr(self._typing_adapter, "sync_penalized_speed", None)
        if sync is not None:
            sync()
        self.penalizedSpeedChanged.emit()

    @Slot(bool)
    def setChordModeEnabled(self, enabled: bool) -> None:
        """更新和弦模式开关并持久化（实时读取配置，无需同步 Adapter）。"""
        if not isinstance(enabled, bool):
            self.chordModeChanged.emit()
            return
        if self.chordModeEnabled == enabled:
            return
        rc = getattr(self._text_adapter, "runtime_config", None)
        updater = getattr(rc, "update_typing_config", None)
        if updater is None:
            self.chordModeChanged.emit()
            return
        updater(chord_mode_enabled=enabled)
        self.chordModeChanged.emit()

    @Slot(bool)
    def setScriptsEnabled(self, enabled: bool) -> None:
        """更新 ott-script（L3）开关并持久化。"""
        # 条件发射：无条件 emit 会把 QML 侧 checked 绑定重新求值，
        # 与 onCheckedChanged 写回形成反馈环；同值时静默返回，
        # 同时避免每次打开设置页都重写 config.json。
        # ADR-722：只认真 bool，毒化发 changed 回滚不落盘。
        if not isinstance(enabled, bool):
            self.scriptsEnabledChanged.emit()
            return
        if self.scriptsEnabled == enabled:
            return
        rc = getattr(self._text_adapter, "runtime_config", None)
        updater = getattr(rc, "update_scripts_enabled", None)
        if updater is None:
            self.scriptsEnabledChanged.emit()
            return
        updater(enabled)
        self.scriptsEnabledChanged.emit()

    # ------------------------------------------------------------------
    # OTT Repo 联邦目录 Slot
    # ------------------------------------------------------------------

    @Slot(result=list)
    def getRepos(self) -> list:
        """返回所有订阅的摘要列表。"""
        # ADR-722：回包非 list 不冒充，深拷贝断别名（嵌套同断）。
        if self._registry_adapter:
            return _deep_copy_list(self._registry_adapter.getRepos())
        return []

    @Slot(str, result="QVariantMap")
    def previewRepoManifest(self, url: str) -> dict:
        """预览 manifest（不订阅）：添加订阅弹窗识别仓库/目录。"""
        # ADR-722：URL 身份整串拒绝（≤4096），无 adapter 时
        # 不回显未校验输入（十万字不再整串回 QML）；回包深拷贝。
        if not is_valid_identity_text(url, _MAX_URL_CHARS):
            return {"url": "", "error": "订阅地址不合法"}
        if self._registry_adapter:
            result = self._registry_adapter.previewRepoManifest(url)
            if not isinstance(result, dict):
                return {"url": url, "error": "预览失败"}
            return _deep_copy_dict(result)
        return {"url": url, "error": "注册表未就绪"}

    @Slot(str)
    def addRepo(self, url: str) -> None:
        """添加一条源仓库订阅。"""
        if self._registry_adapter:
            self._registry_adapter.addRepo(url)
        else:
            # ADR-636：无适配器回失败，否则添加弹窗 _awaitingAdd
            # 永久停留、发现页订阅行卡在「订阅中」。
            self.reposLoadFailed.emit("订阅管理不可用，无法添加订阅")

    @Slot(bool)
    def refreshRegistryIndex(self, force: bool = False) -> None:
        """刷新联邦注册表索引（发现页只读展示；force 才绕过缓存读）。"""
        if self._registry_adapter:
            self._registry_adapter.refreshRegistryIndex(force is True)
        else:
            # ADR-636：无适配器回失败，否则发现页 _loading 永久转圈。
            self.registryIndexFailed.emit("注册表不可用")

    @Slot(result=object)
    def getRegistryIndex(self) -> dict:
        """返回最近一次加载的注册表索引 payload，未加载过为空 dict。"""
        # ADR-722：回包非 dict 不冒充，深拷贝断别名（嵌套同断）。
        if self._registry_adapter:
            return _deep_copy_dict(self._registry_adapter.getRegistryIndex())
        return {}

    @Slot(str)
    def removeRepo(self, url: str) -> None:
        """移除一条源仓库订阅。"""
        if self._registry_adapter:
            self._registry_adapter.removeRepo(url)
        else:
            self.reposLoadFailed.emit("订阅管理不可用，无法移除订阅")

    @Slot(str, bool)
    def setRepoEnabled(self, url: str, enabled: bool) -> None:
        """启用/禁用一条源仓库订阅。"""
        if self._registry_adapter:
            self._registry_adapter.setRepoEnabled(url, enabled)
        else:
            self.reposLoadFailed.emit("订阅管理不可用，无法更新订阅")

    @Slot(str, str)
    def setRepoPinnedRef(self, url: str, ref: str) -> None:
        """设置/清除一条源仓库订阅的 tag 钉扎（D2-part2，见 ADR-417）。

        空 ref = 清除钉扎；非法 ref 或地址不支持钉扎时适配器经
        reposLoadFailed 报错，QML 在 RepoConfigDialog 内展示。
        """
        if self._registry_adapter:
            self._registry_adapter.setRepoPinnedRef(url, ref)
        else:
            self.reposLoadFailed.emit("订阅管理不可用，无法设置钉扎")

    @Slot(str)
    def confirmRepoTrust(self, url: str) -> None:
        """用户确认信任一条源仓库订阅（TOFU pending → verified）。"""
        if self._registry_adapter:
            self._registry_adapter.confirmRepoTrust(url)
        else:
            self.reposLoadFailed.emit("订阅管理不可用，无法确认信任")

    @Slot(str)
    def rejectRepoTrust(self, url: str) -> None:
        """用户拒绝信任一条源仓库订阅（TOFU pending → unverified）。"""
        if self._registry_adapter:
            self._registry_adapter.rejectRepoTrust(url)
        else:
            self.reposLoadFailed.emit("订阅管理不可用，无法拒绝信任")

    @Slot()
    def refreshRepos(self) -> None:
        """重新加载所有订阅的 manifest 摘要。"""
        if self._registry_adapter:
            self._registry_adapter.refreshRepos()
        else:
            self.reposLoadFailed.emit("订阅管理不可用")

    @Slot(str)
    def refreshRepo(self, url: str) -> None:
        """强制刷新单条订阅的 manifest。"""
        if self._registry_adapter:
            self._registry_adapter.refreshRepo(url)
        else:
            self.reposLoadFailed.emit("订阅管理不可用")

    @Slot()
    def loadFederatedEntries(self) -> None:
        """加载联邦聚合条目（同步读已存快照，零网络）。"""
        if self._registry_adapter:
            self._registry_adapter.loadFederatedEntries()
        else:
            # ADR-636：无适配器回失败，空列表不再冒充「没有条目」。
            self.registryFederatedEntriesLoadFailed.emit("开源文库不可用")

    @Slot(str)
    def refreshFederatedSource(self, authority: str) -> None:
        """源（authority）级强制刷新：只物化该源并重发条目列表（组头刷新）。"""
        if self._registry_adapter:
            self._registry_adapter.refreshSourceEntries(authority)
        else:
            # ADR-636：源级失败只发源状态（与适配器内源级失败同口径），
            # 不盖整列表；组头/源详情据此清刷新态并显示失败。
            import time

            self.federatedSourceStatusChanged.emit(
                clean_identity_text(authority, _MAX_URL_CHARS),
                {
                    "state": "failed",
                    "message": "开源文库不可用",
                    "checked_at": time.time(),
                },
            )

    @Slot()
    def refreshFederatedAll(self) -> None:
        """全部源强制刷新（随机源抽新 + 静态源换新）：重新物化并重发条目列表。"""
        if self._registry_adapter:
            self._registry_adapter.refreshAllSources()
        else:
            self.registryFederatedEntriesLoadFailed.emit("开源文库不可用")

    @Slot(str, str, int)
    def setSourceRefreshOverride(
        self, authority: str, mode: str, interval_seconds: int
    ) -> None:
        """用户 per-source 刷新间隔覆盖。"""
        # ADR-637：写不进配置必回失败——此前静默，下拉显示未生效值。
        # ADR-722：authority 身份/mode 枚举/间隔计数先校验再
        # 派发，下游 unhashable 不崩；非法走既有失败信号不落盘。
        interval = _nonnegative_int(interval_seconds)
        if (
            not is_valid_identity_text(authority, _MAX_URL_CHARS)
            or mode not in ("static", "interval", "on_demand")
            or interval is None
        ):
            self.sourceRefreshOverrideChangeFailed.emit("刷新频率参数无效")
            return
        rc = self._source_override_config()
        if rc is None:
            self.sourceRefreshOverrideChangeFailed.emit("刷新频率设置不可用")
            return
        rc.set_source_refresh_override(authority, mode, interval)

    @Slot(str)
    def clearSourceRefreshOverride(self, authority: str) -> None:
        if not is_valid_identity_text(authority, _MAX_URL_CHARS):
            self.sourceRefreshOverrideChangeFailed.emit("刷新频率参数无效")
            return
        rc = self._source_override_config()
        if rc is None:
            self.sourceRefreshOverrideChangeFailed.emit("刷新频率设置不可用")
            return
        rc.clear_source_refresh_override(authority)

    def _source_override_config(self):
        """刷新覆盖写入口的配置就绪判定（无适配器/catalog/配置 → None）。"""
        if self._registry_adapter is None or self._registry_adapter.catalog is None:
            return None
        return getattr(self._registry_adapter, "_runtime_config", None)

    @Slot(result="QVariantMap")
    def getFederatedSourceStatuses(self) -> dict:
        """返回 per-authority 源健康状态（进入开源文库时同步初始化芯片）。"""
        # ADR-722：回包非 dict 不冒充，深拷贝断别名（嵌套同断）。
        if self._registry_adapter:
            return _deep_copy_dict(self._registry_adapter.source_statuses)
        return {}

    @Slot(result="QVariantMap")
    def getSourceRefreshOverrides(self) -> dict:
        if self._registry_adapter is None or self._registry_adapter.catalog is None:
            return {}
        rc = getattr(self._registry_adapter, "_runtime_config", None)
        if rc is None:
            return {}
        overrides = getattr(
            getattr(rc, "source_refresh_overrides", None), "overrides", None
        )
        return _deep_copy_dict(overrides)

    @Slot(str, str)
    def loginWenlai(self, username: str, password: str) -> None:
        # ADR-633：无适配器回失败信号，否则登录对话框转圈/禁用永久停留
        # （ADR-632 更新检查同款）。
        if self._wenlai_adapter:
            self._wenlai_adapter.login(username, password)
        else:
            self.wenlaiLoginResult.emit(False, "晴发文登录不可用")

    @Slot()
    def logoutWenlai(self) -> None:
        if self._wenlai_adapter:
            self._wenlai_adapter.logout()
        else:
            # ADR-637：无适配器先回滚登录态显示，再报失败（不静默）。
            self.wenlaiLoginStateChanged.emit()
            self.wenlaiSettingsChangeFailed.emit("晴发文退出登录不可用")

    @Slot()
    def loadRandomWenlaiText(self) -> None:
        if not self._wenlai_adapter:
            self._on_wenlai_load_failed("晴发文载文不可用")
            return
        if self._wenlai_adapter.text_loading:
            return
        self._prepare_for_wenlai_load()
        self._wenlai_adapter.loadRandomText()

    @Slot()
    def loadNextWenlaiSegment(self) -> None:
        if not self._wenlai_adapter:
            self._on_wenlai_load_failed("晴发文载文不可用")
            return
        if self._wenlai_adapter.text_loading:
            return
        self._prepare_for_wenlai_load()
        self._wenlai_adapter.loadNextSegment()

    @Slot()
    def loadNextWenlaiSegmentWithScore(self) -> None:
        # ADR-637：无适配器与在飞分开——无适配器回载文失败（此前合并
        # 静默，绕过 loadNextWenlaiSegment 的失败信号）；在飞必有回包，
        # 仍静默。失败时不复制成绩、不置 pending。
        if not self._wenlai_adapter:
            self._on_wenlai_load_failed("晴发文载文不可用")
            return
        if self._wenlai_adapter.text_loading:
            return
        self._coordinator.pending_wenlai_score_text = (
            self._build_current_score_plain_text()
        )
        self._copy_text_to_clipboard(self._coordinator.pending_wenlai_score_text)
        self.loadNextWenlaiSegment()

    @Slot()
    def loadPrevWenlaiSegment(self) -> None:
        if not self._wenlai_adapter:
            self._on_wenlai_load_failed("晴发文载文不可用")
            return
        if self._wenlai_adapter.text_loading:
            return
        self._prepare_for_wenlai_load()
        self._wenlai_adapter.loadPrevSegment()

    def _prepare_for_wenlai_load(self) -> None:
        self._coordinator.prepare_for_wenlai_load(self)

    @Slot()
    def refreshWenlaiDifficulties(self) -> None:
        if self._wenlai_adapter:
            self._wenlai_adapter.refreshDifficulties()
        else:
            self.wenlaiOptionsLoadFailed.emit("difficulties", "晴发文难度加载不可用")

    @Slot()
    def refreshWenlaiCategories(self) -> None:
        if self._wenlai_adapter:
            self._wenlai_adapter.refreshCategories()
        else:
            self.wenlaiOptionsLoadFailed.emit("categories", "晴发文分类加载不可用")

    @Slot(str, int, int, str, str, bool)
    def updateWenlaiConfig(
        self,
        base_url: str,
        length: int,
        difficulty_level: int,
        category: str,
        segment_mode: str,
        strict_length: bool,
    ) -> None:
        if self._wenlai_adapter:
            self._wenlai_adapter.updateConfig(
                base_url,
                length,
                difficulty_level,
                category,
                segment_mode,
                strict_length,
            )
        else:
            # ADR-637：先发配置变更让控件回滚到实际值，再报失败。
            self.wenlaiConfigChanged.emit()
            self.wenlaiSettingsChangeFailed.emit("晴发文设置不可用")

    # ==========================================
    # AI 智能推荐
    # ==========================================

    @Slot()
    def requestAiText(self) -> None:
        """请求 AI 生成文本。"""
        if self._ai_text_adapter:
            self._typing_adapter.prepare_for_text_load()
            self._ai_text_adapter.requestAiText()
        else:  # ADR-634: 无适配器回失败，不静默无事
            self.aiTextFailed.emit("AI 生成不可用")

    @Property(bool, notify=aiTextLoadingChanged)
    def aiTextLoading(self) -> bool:
        return (
            _clean_bool(self._ai_text_adapter.loading)
            if self._ai_text_adapter
            else False
        )

    @Property(str, notify=aiConfigChanged)
    def aiBaseUrl(self) -> str:
        return (
            clean_bounded_text(self._ai_text_adapter.base_url, _MAX_URL_CHARS)
            if self._ai_text_adapter
            else ""
        )

    @Property(str, notify=aiConfigChanged)
    def aiModel(self) -> str:
        return (
            clean_bounded_text(self._ai_text_adapter.model, _MAX_TITLE_CHARS)
            if self._ai_text_adapter
            else ""
        )

    @Property(str, notify=aiConfigChanged)
    def aiApiFormat(self) -> str:
        if not self._ai_text_adapter:
            return "openai_chat"
        return (
            clean_bounded_text(self._ai_text_adapter.api_format, _MAX_TITLE_CHARS)
            or "openai_chat"
        )

    @Property(int, notify=aiConfigChanged)
    def aiMaxChars(self) -> int:
        return (
            clamp_integral(self._ai_text_adapter.max_chars, 50, 100000, 300)
            if self._ai_text_adapter
            else 300
        )

    @Property(bool, notify=aiConfigChanged)
    def hasAiApiKey(self) -> bool:
        return (
            _clean_bool(self._ai_text_adapter.has_api_key)
            if self._ai_text_adapter
            else False
        )

    @Slot(str, result=bool)
    def updateAiApiKey(self, api_key: str) -> bool:
        if self._ai_text_adapter:
            return _clean_bool(self._ai_text_adapter.updateApiKey(api_key))
        return False

    @Slot(str)
    def updateAiBaseUrl(self, base_url: str) -> None:
        if self._ai_text_adapter:
            self._ai_text_adapter.updateBaseUrl(base_url)
        else:
            # ADR-637：先回滚控件到实际配置，再报失败（不静默丢输入）。
            self.aiConfigChanged.emit()
            self.aiConfigChangeFailed.emit("AI 设置不可用")

    @Slot(str)
    def updateAiModel(self, model: str) -> None:
        if self._ai_text_adapter:
            self._ai_text_adapter.updateModel(model)
        else:
            # ADR-637：先回滚控件到实际配置，再报失败（不静默丢输入）。
            self.aiConfigChanged.emit()
            self.aiConfigChangeFailed.emit("AI 设置不可用")

    @Slot(str)
    def updateAiApiFormat(self, api_format: str) -> None:
        if self._ai_text_adapter:
            self._ai_text_adapter.updateApiFormat(api_format)
        else:
            # ADR-637：先回滚控件到实际配置，再报失败（不静默丢输入）。
            self.aiConfigChanged.emit()
            self.aiConfigChangeFailed.emit("AI 设置不可用")

    @Slot(int)
    def updateAiMaxChars(self, max_chars: int) -> None:
        if self._ai_text_adapter:
            self._ai_text_adapter.updateMaxChars(max_chars)
        else:
            # ADR-637：先回滚控件到实际配置，再报失败（不静默丢输入）。
            self.aiConfigChanged.emit()
            self.aiConfigChangeFailed.emit("AI 设置不可用")

    # ==========================================
    # 字体管理
    # ==========================================

    @Property(str, notify=readerFontPathChanged)
    def readerFontPath(self) -> str:
        """当前阅读字体的文件路径，供 QML FontLoader 使用。"""
        path = self._reader_font_path
        return path if isinstance(path, str) and len(path) <= _MAX_URL_CHARS else ""

    @Slot(str)
    def setReaderFontPath(self, file_path: str) -> None:
        # ADR-712：超长路径拒绝（不截断、不落盘、不发信号）；
        # 空串为合法清除。清洗口径与 config 侧 clean_local_path 一致。
        if (
            not isinstance(file_path, str)
            or len(file_path) > _MAX_URL_CHARS
            or "\x00" in file_path
        ):
            return
        if self._reader_font_path == file_path:
            return
        self._reader_font_path = file_path
        self._save_reader_font_path(file_path)
        self.readerFontPathChanged.emit()

    # ADR-635：无字体适配器回失败信号——否则加载失败与「暂无字体」
    # 同貌、增删静默、删除进行中标志永久停留（ADR-630 错误行与
    # 对话框空态门控已承接，缺的只是无适配器时发信号）。
    @Slot()
    def loadFonts(self) -> None:
        if self._font_adapter:
            self._font_adapter.loadFonts()
        else:
            self.fontsLoadFailed.emit("字体管理不可用")

    @Slot(str)
    def addFont(self, file_path: str) -> None:
        if self._font_adapter:
            self._font_adapter.addFont(file_path)
        else:
            self.fontAdded.emit(False, "字体管理不可用")

    @Slot(str)
    def removeFont(self, name: str) -> None:
        if not self._font_adapter:
            self.fontRemoved.emit(False, "字体管理不可用")
            return
        if (
            not isinstance(name, str)
            or not name
            or "\x00" in name
            or clean_identity_text(name, 512) != name
        ):
            self.fontRemoved.emit(False, "字体名称不能为空")
            return

        # 原子操作：若删除的是当前字体，先切换到其它可用字体再删除
        entries = self._font_adapter.list_fonts()
        if not isinstance(entries, (list, tuple)):
            entries = []
        target = next((e for e in entries if getattr(e, "name", None) == name), None)
        target_path = getattr(target, "file_path", None)
        if (
            target
            and isinstance(target_path, str)
            and target_path == self._reader_font_path
        ):
            fallback = next(
                (
                    e
                    for e in entries
                    if isinstance(getattr(e, "file_path", None), str)
                    and e.file_path != target_path
                ),
                None,
            )
            if fallback:
                self.setReaderFontPath(fallback.file_path)

        self._font_adapter.removeFont(name)

    @staticmethod
    def _dialog_import_paths(files: object, kind: str) -> list[str]:
        """对话框选中文件 → 本类可导入路径（ADR-867）。

        直选文件与压缩包混选同口径：统一成 file:// 地址经
        分类单点 import_expand 分组（压缩包展开、统一封
        顶、展开成员占压缩包在队列中的位置，与拖放/粘贴/
        命令行一致），只取本对话框那一类——字体对话框选
        的包里混着文本不顺手打开文本预览，上下文不串。
        直选文件按后缀照收（不存在也收，成败由下游承接，
        与 ADR-862 前一致）；坏包/空包/包内无本类文件回
        空列表，调用方走各自既有失败信号，不静默无事。
        """
        if not isinstance(files, (list, tuple)):
            return []
        from pathlib import Path

        urls = [
            Path(f).absolute().as_uri()
            for f in files
            if isinstance(f, str) and f and "\x00" not in f
        ]
        groups = dict(_classify_import_urls_core(urls))
        return [
            path for path in (file_url_to_path(u) for u in groups.get(kind, [])) if path
        ]

    @Slot()
    def openFontFileDialog(self) -> None:
        """打开系统文件对话框选择字体文件（ADR-844 可多选）。

        字体是库条目、彼此独立，多选后逐个入库、汇总回报
        （FontAdapter.addFonts）；只选一个时走原 addFont，
        成功/失败文案与单选时代逐字一致。ADR-867 过滤器
        认压缩包：包内字体展开后同口径入库（封顶 100），
        包内无字体发失败信号明说，不静默。
        """
        if not self._font_adapter:
            # ADR-635：无适配器先报失败，不让用户选完文件才发现无事发生。
            self.fontAdded.emit(False, "字体管理不可用")
            return
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)
        dialog.setNameFilter(
            "字体文件 (*.ttf *.otf *.ttc *.ttf.gz *.otf.gz *.ttc.gz *.ttf.bz2 *.otf.bz2 *.ttc.bz2 *.ttf.xz *.otf.xz *.ttc.xz *.ttf.Z *.otf.Z *.ttc.Z *.ttf.lzma *.otf.lzma *.ttc.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"
        )
        dialog.setWindowTitle("选择字体文件")
        if dialog.exec() and dialog.selectedFiles():
            files = self._dialog_import_paths(dialog.selectedFiles(), "font")
            if len(files) == 1:
                self.addFont(files[0])
            elif files:
                self._font_adapter.addFonts(files)
            else:
                self.fontAdded.emit(False, "压缩包里没有可导入的字体文件")

    @Slot()
    def openTextFileDialog(self) -> None:
        """打开系统文件对话框导入文本文件。只读取前 20 行用于预览，上传时直接传输文件。

        ADR-862 对话框可多选（至多 20 个，与拖放/粘贴/命令行
        队列口径一致）：只选一个走原预览回流（文案逐字不
        变），多选经 request_open_text_files 发
        openTextFilesRequested 进 MainDropImport 导入队列
        逐个预览确认（成功/取消跳过/读失败自动推进）。
        ADR-867 过滤器认压缩包：包内文本展开后同口径进
        预览/队列（封顶 20），包内无文本发空预览对，页面
        弹导入失败（与读失败同承接面），不静默。ADR-870
        过滤器认 .epub：章节展开后同口径进预览/队列，
        坏书/无正文同走空预览对。ADR-871 过滤器认
        .docx/.odt：正文抽成单个文本同口径进预览，
        坏文档/无正文同走空预览对。ADR-875 过滤
        器认 .pptx/.xlsx/.odp/.ods：幻灯片文字/
        表格单元格抽成单个文本同口径进预览，坏
        文档/无正文同走空预览对。ADR-872 过滤器认
        .html/.htm/.xhtml/.rtf：正文抽成单个文本同
        口径进预览，坏文件/无正文同走空预览对。
        ADR-873 过滤器认 .pdf：文字层抽成单个文本
        同口径进预览，加密/扫描型/坏文件同走空预
        览对。ADR-874 过滤器认 .srt/.vtt/.ass/.ssa：
        台词抽成单个文本同口径进预览，无台词/坏文
        件同走空预览对。ADR-876 过滤器认 .lrc 与
        .csv/.tsv：歌词/单元格抽成单个文本同口径
        进预览，无歌词/全空/坏文件同走空预览对。
        ADR-877 过滤器认 .eml/.mbox：主题+正文
        抽成单个文本同口径进预览，无正文/坏文
        件同走空预览对。ADR-878 过滤器认 .fb2：
        书名+正文抽成单个文本同口径进预览，
        坏书/无正文同走空预览对。ADR-879 过
        滤器认 .mhtml/.mht：标题+正文抽成单
        个文本同口径进预览，坏存档/无正文同
        走空预览对。ADR-880 过滤器认 .ipynb：
        单元正文抽成单个文本同口径进预览，
        坏笔记本/无正文同走空预览对。ADR-881
        过滤器认 .ttml/.dfxp/.sbv/.smi/.sami：
        台词抽成单个文本同口径进预览，无台
        词/坏文件同走空预览对。ADR-882 过
        滤器认 .xmind/.mm/.opml：节点文字
        抽成单个文本同口径进预览，无节点文
        字/坏文件同走空预览对。ADR-883
        过滤器认 .po/.pot：原文与译文抽成
        单个文本同口径进预览，无句子/坏文
        件同走空预览对。ADR-884 过滤器认
        .bib/.ris/.nbib：题名与摘要抽成单
        个文本同口径进预览，无条目文字/坏
        文件同走空预览对。ADR-885 过滤器认
        .ics/.ical/.vcf/.vcard：标题与说明
        抽成单个文本同口径进预览，无条目
        文字/坏文件同走空预览对。ADR-886
        过滤器认 .tex/.org/.rst/.adoc/
        .asciidoc：正文抽成单个文本同口径
        进预览，无正文/坏文件同走空预览对。
        ADR-887 过滤器认 .fountain/.fdx：
        场景与对白抽成单个文本同口径进预
        览，无正文/坏文件同走空预览对。
        ADR-895 过滤器认 .mid/.midi/.kar：
        歌词抽成单个文本同口径进预览，无
        歌词/坏文件同走空预览对。ADR-896
        过滤器认 .ofd：正文抽成单个文本同
        口径进预览，无正文/坏文件同走空预
        览对。ADR-897 过滤器认 .mobi/.azw/
        .azw3/.prc：正文抽成单个文本同口径
        进预览，无正文/坏文件同走空预览对。
        ADR-900 过滤器认 .xliff/.xlf/
        .sdlxliff/.tmx：原文与译文抽成单个
        文本同口径进预览，无句子/坏文件同走
        空预览对。ADR-901 过滤器认办公变体
        （宏/模板/放映/绘图/扁平 ODF）：正文
        抽成单个文本同口径进预览，宏部件从
        不读、不执行，坏文档/无正文同走空预
        览对。ADR-902 过滤器认 .rss/.atom/
        .rdf：标题与正文抽成单个文本同口径
        进预览，无条目文字/坏文件同走空预览
        对。ADR-903 过滤器认 .enex：笔记标
        题与正文抽成单个文本同口径进预览，
        无标题正文/坏文件同走空预览对。
        ADR-904 过滤器认 .xps/.oxps：逐页正
        文抽成单个文本同口径进预览，无正文/
        坏文件同走空预览对。ADR-905 过滤器
        认 .apkg/.colpkg：卡片字段文字抽成
        单个文本同口径进预览，无卡片文字/
        坏文件同走空预览对。ADR-906 过滤器
        认 .doc/.dot/.xls/.xlt/.ppt/.pps：
        正文抽成单个文本同口径进预览，无正
        文/坏文件同走空预览对。ADR-907 过
        滤器认 .msg：主题与正文抽成单个文
        本同口径进预览，无正文/坏文件同走
        空预览对。
        ADR-910 过滤器认 .webarchive：
        Safari 存档标题与正文抽成单个文本同口径
        进预览，坏存档/无正文同走空预览对。
        ADR-911 过滤器认 .vsdx/.vsdm/.vstx/
        .vstm/.vssx/.vssm：Visio 形状文字抽成
        单个文本同口径进预览，宏部件从不读、
        不执行，无形状文字/坏文件同走空预览对。
        ADR-912 过滤器认 .drawio/.dio/
        .excalidraw/.svg/.svgz：图表标签文字抽
        成单个文本同口径进预览，脚本/图片数据
        从不读、不执行，无标签文字/坏文件同走
        空预览对。
        ADR-913 过滤器认 .dxf：CAD 图纸标注
        文字抽成单个文本同口径进预览，几何/
        字段表达式从不读、不执行，无标注文字
        /坏文件同走空预览对。
        ADR-914 过滤器认 .kml/.kmz/.gpx：地
        理标注名称与说明抽成单个文本同口径进
        预览，坐标/样式/网络链接从不读、不抓
        取，无名称说明/坏文件同走空预览对。
        ADR-915 过滤器认 .m3u/.m3u8/.pls/
        .cue/.xspf/.asx：播放列表曲目文字抽
        成单个文本同口径进预览，路径/链接从
        不读、不抓取，无曲目文字/坏文件同走
        空预览对。
        ADR-916 过滤器认 .musicxml/.mxl/
        .mscz/.mscx：乐谱歌词与谱面文字抽
        成单个文本同口径进预览，音高/排版
        从不读，无歌词文字/坏文件同走空预
        览对。
        ADR-917 过滤器认 .resx/.strings/
        .arb/.ftl/.mo：本地化翻译文案抽成
        单个文本同口径进预览，键名/元数据
        从不读，无文案/坏文件同走空预览对。
        ADR-918 过滤器认 .ps/.eps/.epsf：
        PostScript 正文抽成单个文本同口径
        进预览，字体/图片数据从不读、不执
        行，无正文/坏文件同走空预览对。
        ADR-919 过滤器认音频后缀：内嵌歌
        词抽成单个文本同口径进预览，音频
        数据/封面图从不读，无歌词/坏文件
        同走空预览对。ADR-920 过滤器认视
        频后缀：内嵌字幕抽成单个文本同口
        径进预览，音视频数据从不读，无字
        幕/坏文件同走空预览对。
        """
        from PySide6.QtWidgets import QFileDialog

        dialog = QFileDialog()
        dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)
        dialog.setNameFilter(
            "文本文件 (*.txt *.md *.markdown *.epub *.docx *.docm *.dotx *.dotm *.odt *.ott *.pptx *.pptm *.potx *.potm *.ppsx *.ppsm *.odp *.otp *.xlsx *.xlsm *.xltx *.xltm *.ods *.ots *.odg *.otg *.fodt *.fodp *.fods *.fodg *.sxw *.stw *.sxg *.sxc *.stc *.sxi *.sti *.sxd *.std *.html *.htm *.xhtml *.rtf *.pdf *.srt *.vtt *.ass *.ssa *.ttml *.dfxp *.sbv *.smi *.sami *.lrc *.csv *.tsv *.eml *.mbox *.fb2 *.mhtml *.mht *.webarchive *.ipynb *.xmind *.mm *.opml *.po *.pot *.bib *.ris *.nbib *.ics *.ical *.vcf *.vcard *.tex *.org *.rst *.adoc *.asciidoc *.fountain *.fdx *.mid *.midi *.kar *.ofd *.mobi *.azw *.azw3 *.prc *.xliff *.xlf *.sdlxliff *.tmx *.rss *.atom *.rdf *.enex *.xps *.oxps *.apkg *.colpkg *.doc *.dot *.xls *.xlt *.ppt *.pps *.msg *.vsdx *.vsdm *.vstx *.vstm *.vssx *.vssm *.drawio *.dio *.excalidraw *.svg *.svgz *.dxf *.kml *.kmz *.gpx *.m3u *.m3u8 *.pls *.cue *.xspf *.asx *.wax *.wvx *.wmx *.musicxml *.mxl *.mscz *.mscx *.resx *.strings *.arb *.ftl *.mo *.ps *.eps *.epsf *.mp3 *.flac *.ogg *.oga *.opus *.spx *.m4a *.m4b *.aac *.wav *.wave *.aif *.aiff *.aifc *.wma *.ape *.mpc *.wv *.tta *.ofr *.ofs *.tak *.dsf *.dff *.mp4 *.m4v *.mov *.qt *.mkv *.webm *.avi *.divx *.wmv *.asf *.flv *.f4v *.3gp *.3g2 *.jpg *.jpeg *.jpe *.jfif *.png *.gif *.webp *.tif *.tiff *.heic *.heif *.hif *.avif *.jxl *.jp2 *.j2k *.psd *.psb *.dng *.cr2 *.nef *.nrw *.arw *.srf *.sr2 *.pef *.srw *.orf *.rw2 *.raf *.obj *.stl *.ply *.gltf *.glb *.dae *.3mf *.amf *.x3d *.wrl *.vrml *.step *.stp *.iges *.igs *.ifc *.3ds *.lwo *.usda *.usdz *.sketch *.xd *.bmml *.canvas *.tldr *.sqlite *.sqlite3 *.db *.xml *.jsonl *.ndjson *.yaml *.yml *.toml *.ini *.cfg *.plist *.properties *.desktop *.directory *.reg *.inf *.service *.mdx *.ifo *.dsl *.dsl.dz *.index *.xdxf *.xdxf.dz *.tbx *.tei *.dita *.ditamap *.nxml *.dbk *.abw *.zabw *.graphml *.ged *.geojson *.topojson *.osm *.gml *.dbf *.tcx *.hwpx *.sla *.scd *.kra *.krz *.kicad_sch *.kicad_pcb *.kicad_sym *.kicad_mod *.fcstd *.xcf *.idml *.ai *.ait *.mmap *.mmat *.xmmap *.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz *.md.gz *.markdown.gz *.txt.bz2 *.md.bz2 *.markdown.bz2 *.txt.xz *.md.xz *.markdown.xz *.txt.Z *.md.Z *.markdown.Z *.txt.lzma *.md.lzma *.markdown.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"
        )
        dialog.setWindowTitle("导入文本文件")
        if dialog.exec() and dialog.selectedFiles():
            files = self._dialog_import_paths(dialog.selectedFiles(), "text")
            if len(files) == 1:
                self._emit_text_file_preview(files[0])
            elif files:
                self.request_open_text_files(files)
            else:
                self.textFileLoaded.emit("")
                self.textFilePathLoaded.emit("")

    @staticmethod
    def _dropped_file_path(url: str, suffixes: tuple[str, ...]) -> str:
        """拖放 URL → 本地路径（ADR-841/843 共用解析）。

        只认 file:// 且扩展名在 suffixes 内（大小写不敏感）；
        非 str、空串、非 file://、扩展名不符一律返回空串，
        调用方据此静默拒绝、不发信号——误拖不惊动页面状态。
        """
        if not isinstance(url, str) or not url:
            return ""
        from urllib.parse import unquote, urlparse

        parsed = urlparse(url)
        if parsed.scheme.lower() != "file":
            return ""
        file_path = unquote(parsed.path)
        # Windows file:///C:/... 去掉盘符前的斜杠；UNC 主机名拼回。
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            file_path = f"//{parsed.netloc}{file_path}"
        elif len(file_path) >= 3 and file_path[0] == "/" and file_path[2] == ":":
            file_path = file_path[1:]
        if not file_path.lower().endswith(suffixes):
            return ""
        return file_path

    @Slot(str, result=bool)
    def loadDroppedTextFile(self, url: str) -> bool:
        """拖放导入文本（ADR-841）：QML DropArea 传 file:// URL。

        只认 .txt/.md/.markdown（与对话框过滤器同口径，
        ADR-847）；不认的直接返回
        False 且不发信号——页面已有表单内容不被误拖清掉。
        认下的文件走与对话框同一条预览回流，读失败发空预览/
        空路径（页面弹导入失败，与对话框一致）。返回 True
        表示已受理（不保证读成功，成败看信号）。
        """
        file_path = self._dropped_file_path(url, (".txt", ".md", ".markdown"))
        if not file_path:
            return False
        self._emit_text_file_preview(file_path)
        return True

    @Slot("QVariantList", result=int)
    def loadDroppedFontFiles(self, urls: list) -> int:
        """拖放批量导入字体（ADR-844）：QML 传 file:// URL 列表。

        逐个只认 file:// 的 .ttf/.otf/.ttc（与字体对话框过滤器
        同口径，ADR-843 单槽已并入本槽），不认的静默跳过；
        认下 0 个返回 0
        不发信号，1 个走原 addFont 单加文案，多个走
        FontAdapter.addFonts 汇总回报。返回认下的个数
        （成败看 fontAdded）。无适配器时与 addFont 同口径
        发失败信号。
        """
        if not isinstance(urls, (list, tuple)):
            return 0
        paths = [
            path
            for path in (
                self._dropped_file_path(url, (".ttf", ".otf", ".ttc")) for url in urls
            )
            if path
        ]
        if not paths:
            return 0
        if len(paths) == 1:
            self.addFont(paths[0])
        elif self._font_adapter:
            self._font_adapter.addFonts(paths)
        else:
            self.fontAdded.emit(False, "字体管理不可用")
        return len(paths)

    @Slot(str, result=bool)
    def loadDroppedSnapshotFile(self, url: str) -> bool:
        """拖放快照预览（ADR-845）：QML DropArea 传 file:// URL。

        只认 .json（与快照对话框过滤器同口径）；不认返回
        False 不发信号。认下只做干跑预览（dry_run=True，
        零写盘）——合并与恢复都是写操作，拖放不替用户
        决定走哪条；预览结果经 charStatsSyncImported
        （dry_run 标记 + path）回设置页状态行，合并按钮
        记住该文件。导入卡已有操作在飞时直接返回 False
        不派发（适配层同名守卫会发失败信号，误清在飞
        操作的 busy 标志）。
        """
        file_path = self._dropped_file_path(url, (".json",))
        if not file_path:
            return False
        adapter = self._char_stats_adapter
        if adapter is not None and adapter.snapshot_import_in_flight:
            return False
        self.charStatsSyncDropPreviewStarted.emit()
        self.importCharStatsSnapshotFrom(file_path, True)
        return True

    @Slot("QVariantList", result=bool)
    def loadDroppedSnapshotFiles(self, urls: list) -> bool:
        """拖放多快照批量预览（ADR-860）：QML 传 file:// 列表。

        逐个只认 file:// 的 .json（与单份同口径），至多
        20 份；认下 0 份返回 False 不发信号。认下只做
        干跑预览（零写盘），逐份结果经
        charStatsSyncBatchImported 回设置页逐行承接、
        成功份进待合并列表。导入已有操作在飞时返回
        False 不派发（与单份同口径，不误清 busy）。
        """
        if not isinstance(urls, (list, tuple)):
            return False
        paths = [
            path
            for path in (self._dropped_file_path(url, (".json",)) for url in urls)
            if path
        ][:20]
        if not paths:
            return False
        adapter = self._char_stats_adapter
        if adapter is None or adapter.snapshot_import_in_flight:
            return False
        self.charStatsSyncDropPreviewStarted.emit()
        adapter.importSnapshots(paths, True)
        return True

    @Slot("QVariantList", result=bool)
    def importCharStatsSnapshotsFrom(self, paths: list) -> bool:
        """批量合并已预览快照（ADR-860）：设置页待合并列表。

        只认至多 20 条非空字符串路径（逐份校验在适配
        层）；派发返回 True、参数全不认返回 False（QML
        据此清 busy）。逐份结果经
        charStatsSyncBatchImported 回设置页：成功份出
        待合并列表、失败份保留可重试。
        """
        if not isinstance(paths, (list, tuple)):
            return False
        clean = [path for path in paths if isinstance(path, str) and path][:20]
        if not clean:
            return False
        adapter = self._char_stats_adapter
        if adapter is None:
            return False
        adapter.importSnapshots(clean, False)
        return True

    @Slot(str, result=bool)
    def loadDroppedText(self, text: str) -> bool:
        """拖入纯文本载文（ADR-846）：QML DropArea 传 text/plain。

        从浏览器/编辑器选中文字拖到窗口，与 Ctrl+V 剪贴板
        载文同路（发文标记解析、段号、不参与排行榜），
        来源标签记「拖放」。非 str / 空白一律返回 False
        不发信号、不动当前会话——误拖不惊动页面状态；
        认下返回 True，成败看载文信号（与剪贴板一致）。
        """
        if not isinstance(text, str) or not text.strip():
            return False
        self._load_clipboard_like_text(
            lambda: self._text_adapter.loadTextFromDroppedText(text)
        )
        return True

    def _emit_text_file_preview(self, file_path: str) -> None:
        """读前 20 行预览并发 textFileLoaded/textFilePathLoaded。

        对话框与拖放共用（ADR-841）；失败发空串对，页面据此弹
        导入失败。只读取前 20 行 / 前 4096 字节用于预览（防止
        单行大文件炸内存），上传时直接传输完整文件。
        """
        try:
            # 只读取前 20 行 / 前 4096 字节用于预览（防止单行大文件炸内存）
            preview_lines = []
            byte_count = 0
            max_preview_bytes = 4096
            from charset_normalizer import from_path

            # ADR-747：from_path 内部打开，特殊文件先 stat 预检。
            ensure_regular_file(file_path)
            result = from_path(file_path).best()
            encoding = result.encoding if result else "utf-8"
            with open_regular_file(file_path, encoding=encoding) as f:
                for i, line in enumerate(f):
                    if i >= 20:
                        preview_lines.append("... [仅显示前 20 行预览]")
                        break
                    line_bytes = len(line.encode("utf-8"))
                    if byte_count + line_bytes > max_preview_bytes:
                        preview_lines.append("... [预览截断，上传时传输完整文件]")
                        break
                    preview_lines.append(line.rstrip("\n\r"))
                    byte_count += line_bytes

            preview = "\n".join(preview_lines)
            self.textFileLoaded.emit(preview)
            self.textFilePathLoaded.emit(file_path)
        except OSError:
            self.textFileLoaded.emit("")
            self.textFilePathLoaded.emit("")

    # ==========================================
    # 键盘设备选择
    # ==========================================

    keyboardDevicesChanged = Signal()
    keyboardDevicesRefreshFailed = Signal(str)
    # ADR-637：设备选择写无监听器失败（先发 changed 回滚勾选，再进错误行）。
    keyboardDevicesChangeFailed = Signal(str)

    @Slot(result="QVariantList")
    def listAvailableInputDevices(self) -> list[dict]:
        """返回设备列表（只读缓存，不触发设备扫描）。

        ADR-470：缓存未建时返回 []，不做首次同步扫描——首扫改由
        refreshInputDevices() 走 worker 派发（QML 首次填表时调它），
        GUI 线程不再有同步 evdev 扫描。
        ADR-722：缓存行毒化不裸崩、条目清洗、返回拷贝断别名。
        """
        if self._cached_devices is None:
            return []
        return self._apply_device_markers(_clean_device_rows(self._cached_devices))

    @Slot(result=bool)
    def refreshInputDevices(self) -> bool:
        """异步重新扫描所有输入设备（ADR-470，收口 ADR-451 I14a）。

        evdev 扫描（逐个打开 /dev/input/event* 读名字/能力）在 worker
        线程跑，GUI 线程只派发；完成后在主线程更新缓存并发
        keyboardDevicesChanged，失败发 keyboardDevicesRefreshFailed。
        返回 True 表示一次刷新已在飞（本次派发或已有在飞扫描），完成
        信号随后到达，QML 据此保持进行中标志；返回 False 表示未派发
        （无 key listener），无信号可等，QML 应立即清标志。
        """
        if not self._key_listener:
            return False
        if self._refreshing_devices is True:
            return True
        self._refreshing_devices = True
        listener = self._key_listener
        self._submit_to_thread_pool(
            fn=listener.get_all_devices,
            on_result=self._on_input_devices_refreshed,
            on_error=self._on_input_devices_refresh_failed,
        )
        return True

    def _on_input_devices_refreshed(self, devices: list[dict]) -> None:
        """扫描完成（主线程）：更新缓存并通知 QML 填表。"""
        self._refreshing_devices = False
        # ADR-722：worker 回包先清洗再驻留缓存，毒化行不进缓存。
        self._cached_devices = _clean_device_rows(devices)
        self.keyboardDevicesChanged.emit()

    def _on_input_devices_refresh_failed(self, message: str) -> None:
        """扫描失败（主线程）：清在飞标志，发失败信号清 QML 标志。"""
        self._refreshing_devices = False
        self.keyboardDevicesRefreshFailed.emit(
            clean_bounded_text(message, _MAX_TITLE_CHARS) or "键盘设备扫描失败"
        )

    def _apply_device_markers(self, devices: list[dict]) -> list[dict]:
        """给设备列表添加 selected/active 标记（纯内存操作，不触 I/O）。"""
        if not self._key_listener:
            return devices

        def _path_set(value: object) -> set[str]:
            if not isinstance(value, (list, tuple)):
                return set()
            return {
                path
                for path in value[:1000]
                if is_valid_identity_text(path, _MAX_IDENTITY_CHARS)
            }

        selected_paths = _path_set(self._key_listener.get_selected_device_paths())
        active_paths = _path_set(self._key_listener.get_active_device_paths())
        has_manual = self._key_listener.has_selected_devices() is True
        for device in devices:
            device["active"] = device["path"] in active_paths
            if has_manual:
                device["selected"] = device["path"] in selected_paths
            else:
                # 自动发现模式：活动设备显示为已勾选
                device["selected"] = device["active"]
        return devices

    @Property(bool, notify=keyboardDevicesChanged)
    def hasManualKeyboardDevices(self) -> bool:
        """是否已配置手动设备选择。"""
        if not self._key_listener:
            return False
        return self._key_listener.has_selected_devices() is True

    @Slot("QVariantList")
    def setKeyboardDevices(self, paths: list) -> None:
        """设置手动选择的设备路径并重启监听器。"""
        # ADR-722：只认 list/tuple of 身份 str（≤512、封顶 100），
        # None 不崩、"abc" 不逐字拆、容器元素不 str() 垃圾化；
        # 非法整动作拒绝不派发，发 changed 回滚勾选 + 失败信号。
        if (
            not isinstance(paths, (list, tuple))
            or len(paths) > 100
            or any(
                not is_valid_identity_text(path, _MAX_IDENTITY_CHARS) for path in paths
            )
        ):
            self.keyboardDevicesChanged.emit()
            self.keyboardDevicesChangeFailed.emit("键盘设备参数无效")
            return
        if not self._key_listener:
            # ADR-637：先发 changed 让勾选回滚到实际选择，再报失败。
            self.keyboardDevicesChanged.emit()
            self.keyboardDevicesChangeFailed.emit("键盘设备设置不可用")
            return
        self._key_listener.restart_with_selection(list(paths))
        self.keyboardDevicesChanged.emit()

    @Slot()
    def resetKeyboardAutoDetect(self) -> None:
        """恢复自动发现模式。"""
        if not self._key_listener:
            self.keyboardDevicesChanged.emit()
            self.keyboardDevicesChangeFailed.emit("键盘设备设置不可用")
            return
        self._key_listener.restart_auto_detect()
        self.keyboardDevicesChanged.emit()

    # ==========================================
    # 字体配置持久化 — 通过 RuntimeConfig.ui.reader_font_path
    # ==========================================

    # ---- 打字历史记录 ----

    @Slot(str)
    def setTrendRange(self, period: str) -> None:
        """设置趋势图时间范围（hour/day/week/month）并刷新。"""
        # ADR-722：只认既有枚举，unhashable/非法不崩不驻留
        # （非法回退 day 为既有语义）。
        self._trend_period = (
            period
            if isinstance(period, str) and period in ("hour", "day", "week", "month")
            else "day"
        )
        self.typingHistorySummaryChanged.emit()

    def _typing_history_summary(self) -> dict:
        """历史聚合回包形状守卫：非 dict 不冒充，缺键由调用方回退。"""
        if not self._typing_history_gateway:
            return {}
        summary = self._typing_history_gateway.get_summary()
        return summary if isinstance(summary, dict) else {}

    @Property(int, notify=typingHistoryChanged)
    def typingHistoryCount(self) -> int:
        if self._typing_history_gateway:
            return _clean_int(self._typing_history_gateway.get_count())
        return 0

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryAverageSpeed(self) -> float:
        return _clean_float(self._typing_history_summary().get("average_speed"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryMaxSpeed(self) -> float:
        return _clean_float(self._typing_history_summary().get("max_speed"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryAverageKeyAccuracy(self) -> float:
        return _clean_float(self._typing_history_summary().get("average_key_accuracy"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryTotalTimeSeconds(self) -> float:
        """历史记录单场耗时 time（秒）原值加总（Phase 50-part1）。"""
        return _clean_float(self._typing_history_summary().get("total_time_seconds"))

    @Property(int, notify=typingHistorySummaryChanged)
    def typingHistoryTotalErrorChars(self) -> int:
        """历史记录单场错误字数 wrongNum 原值加总（Phase 57-part1）。"""
        return _clean_int(self._typing_history_summary().get("total_error_chars"))

    @Property(int, notify=typingHistorySummaryChanged)
    def typingHistoryTotalCorrectChars(self) -> int:
        """历史记录单场正确字数（字数减错误字数，下限钳制为 0）加总（Phase 59-part1）。"""
        return _clean_int(self._typing_history_summary().get("total_correct_chars"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryMaxPeakSpeed(self) -> float:
        """历史记录各场 peakSpeed 原值的最大值，取整 1 位小数（Phase 66-part1）。"""
        return _clean_float(self._typing_history_summary().get("max_peak_speed"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryAverageAccuracy(self) -> float:
        """历史记录各场正确率的均值，取整 2 位小数（Phase 67-part1）。"""
        return _clean_float(self._typing_history_summary().get("average_accuracy"))

    @Property(float, notify=typingHistorySummaryChanged)
    def typingHistoryAveragePeakSpeed(self) -> float:
        """历史记录各场峰值速度的均值，取整 1 位小数（Phase 70-part1）。"""
        return _clean_float(self._typing_history_summary().get("average_peak_speed"))

    @Property("QVariantList", notify=typingHistoryChanged)
    def typingHistoryRecords(self) -> list:
        # ADR-722：回包非 list 不冒充，行清洗（NaN/十万字不进
        # Property）且与网关内部列表断别名。
        if self._typing_history_gateway:
            return _clean_history_rows(self._typing_history_gateway.get_records(50))
        return []

    @Property("QVariantList", notify=typingHistorySummaryChanged)
    def typingHistoryDailyTrend(self) -> list:
        if self._typing_history_gateway:
            period = self._trend_period
            if period not in ("hour", "day", "week", "month"):
                period = "day"
            return _clean_history_rows(self._typing_history_gateway.get_trend(period))
        return []

    @Property(int, notify=typingHistoryChanged)
    def typingHistoryMaxRecords(self) -> int:
        rc = getattr(self._text_adapter, "runtime_config", None)
        if rc:
            return clamp_integral(
                getattr(rc, "typing_history_max_records", 2000), 100, 100000, 2000
            )
        return 2000

    @Slot(int)
    def setTypingHistoryMaxRecords(self, max_records: int) -> None:
        """更新打字历史最大保留条数。"""
        # ADR-722：只认整数并钳 config 值域 [100, 100000]，
        # 毒化不派发不落盘，发 changed 回滚控件。
        cleaned = clamp_integral(max_records, 100, 100000, -1)
        if cleaned < 0:
            self.typingHistoryChanged.emit()
            return
        rc = getattr(self._text_adapter, "runtime_config", None)
        if not rc:
            return
        rc.update_typing_history_max_records(cleaned)
        # 如果当前记录数超过新上限，截断（ADR-682：经网关，
        # 落盘失败不抛穿 Slot、读路径已按新上限裁剪）
        if self._typing_history_gateway:
            self._typing_history_gateway.set_max_records(
                clamp_integral(
                    getattr(rc, "typing_history_max_records", cleaned),
                    100,
                    100000,
                    cleaned,
                )
            )
        self.typingHistoryChanged.emit()

    def _load_reader_font_path(self) -> str:
        """从 config.json 的 ui.reader_font_path 读取。

        font_config.json legacy 迁移已随 ADR-013 移入配置 v1→v2 迁移（Lane A），
        这里只读当前配置，不再执行文件迁移。
        """
        result = self._text_adapter.runtime_config._ui_get(
            "reader_font_path", default=""
        )
        # ADR-712：config 对象被改毒时也不把容器/超长值
        # 送进 Property(str)；只认合法路径身份。
        if isinstance(result, str) and len(result) <= 4096:
            return result
        return ""

    def _save_reader_font_path(self, file_path: str) -> None:
        """通过 RuntimeConfig 持久化 reader_font_path 到 config.json。"""
        if not isinstance(file_path, str) or len(file_path) > _MAX_URL_CHARS:
            return
        rc = getattr(self._text_adapter, "runtime_config", None)
        updater = getattr(rc, "update_ui_config", None)
        if updater is not None:
            updater(reader_font_path=file_path)
