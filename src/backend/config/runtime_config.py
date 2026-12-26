import copy
import json
import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from ..ott_sdk.normalize import is_valid_ipfs_cid
from ..ott_sdk.pinning import is_valid_repo_ref, pinned_manifest_url
from ..ott_sdk.trust import (
    TRUST_STATES,
    decide_user_confirm,
    decide_user_reject,
)
from ..utils.atomic_write import (
    atomic_write_text,
    commit_staged,
    stage_bytes,
)
from ..utils.logger import log_error, log_info
from ..utils.file_lock import merge_changed as _merge_changed
from ..utils.file_lock import sidecar_lock as _config_lock
from ..utils.file_read import (
    MAX_LOCAL_JSON_BYTES,
    FileTooLargeError,
    open_regular_file,
    read_text_limited,
)
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import (
    bounded_json_load,
    bounded_json_loads,
    clean_bounded_json_value,
)
from ..utils.safe_numbers import clamp_finite_int, finite_float, finite_int
from .app_paths import (
    builtin_ott_repo_url,
    default_ott_hub_url,
    user_config_dir,
    user_config_path,
)
from ..models.dto.score_dto import SCORE_TEXT_OPTIONAL_KEYS
from .text_source_config import TextSourceConfig, TextSourceEntry

# ADR-708：配置读回值域封顶（防毒化口径，非业务配额）。config.json
# 可被手改/同步工具/旧版本写坏：十万字 URL、10**30 的 TTL 与
# 上限、五千条镜像此前全部原样入内存并写回驻留。封顶取合法
# 量级数十倍以上，正常配置逐字不变。
_MAX_URL_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_TTL_SECONDS = 31_536_000  # 一年
_MAX_LIST_ITEMS = 1000


def _bounded_str(value: Any, limit: int) -> str:
    """只认 str 并截断到 limit；非 str 回空串。"""
    return value[:limit] if isinstance(value, str) else ""


def _capped_int(value: Any, low: int, high: int, default: int) -> int:
    """finite_int 后钳到 [low, high]（clamp_finite_int 同口径）。"""
    return clamp_finite_int(value, low, high, default)


# ADR-712：本地路径身份上限（与 ADR-704/708 身份类同口径）。
# 路径超界拒绝而非截断——截断出的路径指向另一个文件，静默错位
# 比回空更坏。合法字体/设备路径远在此界内，正常值逐字不变。
MAX_LOCAL_PATH_CHARS = 4096


def clean_local_path(value: Any) -> str:
    """本地路径清洗单点：只认非空 str 且 ≤4096 字，否则回空串。"""
    if isinstance(value, str) and 0 < len(value) <= MAX_LOCAL_PATH_CHARS:
        return value
    return ""


def clean_ui_section(value: Any) -> dict[str, Any]:
    """ui 段清洗单点（ADR-713）：未知键有界保留、毒化键丢弃。

    ui 段由 RuntimeConfig 与 RinUI AppUIConfigManager 双写，
    未知键（含 RinUI 主题键与 reader_font_path）须前向兼容
    保留，但此前原样驻留：十万字字符串/五千键/深嵌套随每次
    保存写回。未知键走 clean_bounded_json_value 全有全无
    清洗（超界整键丢弃不截断），键数封顶 256；reader_font_path
    是已知路径身份，仍走 clean_local_path（ADR-712）。
    """
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
    for key, item in value.items():
        if len(result) >= 256:
            break
        if not isinstance(key, str) or not key or len(key) > 128:
            continue
        if key == "reader_font_path":
            if clean_local_path(item):
                result[key] = item
            continue
        cleaned = clean_bounded_json_value(item)
        if cleaned is not None:
            result[key] = cleaned
    return result


@dataclass
class WenlaiConfig:
    """晴发文服务配置。

    注意：_safe_int/_safe_str 负责 JSON 类型转换（_from_dict 中调用），
    __post_init__ 负责范围校验。两者分工不同，并非重复。
    """

    base_url: str = "https://qingfawen.fcxxz.com"
    length: int = 0
    difficulty_level: int = 0
    category: str = ""
    segment_mode: str = "manual"
    strict_length: bool = False
    username: str = ""
    display_name: str = ""
    user_id: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.base_url, str) or not self.base_url.strip():
            self.base_url = "https://qingfawen.fcxxz.com"
        if not isinstance(self.category, str):
            self.category = ""
        if not isinstance(self.segment_mode, str):
            self.segment_mode = "manual"
        if not isinstance(self.username, str):
            self.username = ""
        if not isinstance(self.display_name, str):
            self.display_name = ""
        self.base_url = _bounded_str(self.base_url, _MAX_URL_CHARS).rstrip("/")
        if not self.base_url:
            self.base_url = "https://qingfawen.fcxxz.com"
        self.category = _bounded_str(self.category, _MAX_LABEL_CHARS)
        self.username = _bounded_str(self.username, _MAX_LABEL_CHARS)
        self.display_name = _bounded_str(self.display_name, _MAX_LABEL_CHARS)
        if not isinstance(self.strict_length, bool):
            self.strict_length = False
        self.length = _capped_int(self.length, 0, 1_000_000, 0)
        self.difficulty_level = _capped_int(self.difficulty_level, 0, 1000, 0)
        self.user_id = _capped_int(self.user_id, -(10**15), 10**15, 0)
        if self.segment_mode not in {"manual", "auto"}:
            self.segment_mode = "manual"


@dataclass
class AiConfig:
    """AI 智能推荐配置。API Key 存 keyring（key='ai_api_key'）。"""

    PROVIDER_DEFAULTS: ClassVar[dict[str, tuple[str, str]]] = {
        "openai": (
            "https://api.openai.com/v1",
            "gpt-4o-mini",
        ),
        "deepseek": (
            "https://api.deepseek.com",
            "deepseek-chat",
        ),
        "qwen": (
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "qwen-turbo",
        ),
    }

    API_FORMATS: ClassVar[frozenset[str]] = frozenset(
        {"openai_chat", "openai_response", "anthropic"}
    )

    provider: str = (
        "deepseek"  # ponytail: input-only, resolved to base_url/model by __post_init__
    )
    base_url: str = ""
    model: str = ""
    api_format: str = "openai_chat"
    timeout: float = 30.0
    max_chars: int = 300

    def __post_init__(self) -> None:
        # ADR-708：枚举先认 str，容器直构不再 unhashable 崩；
        # base_url/model 非 str 回空串后由 provider 缺省填充。
        if not isinstance(self.provider, str) or (
            self.provider not in self.PROVIDER_DEFAULTS
        ):
            self.provider = "deepseek"
        if not isinstance(self.api_format, str) or (
            self.api_format not in self.API_FORMATS
        ):
            self.api_format = "openai_chat"
        self.base_url = _bounded_str(self.base_url, _MAX_URL_CHARS)
        self.model = _bounded_str(self.model, _MAX_LABEL_CHARS)
        self._resolve_defaults()

    def _resolve_defaults(self) -> None:
        defaults = self.PROVIDER_DEFAULTS.get(self.provider)
        if defaults:
            if not self.base_url:
                self.base_url = defaults[0]
            if not self.model:
                self.model = defaults[1]
        self.timeout = finite_float(self.timeout, 30.0)
        self.timeout = min(max(self.timeout, 5.0), 600.0)
        self.max_chars = _capped_int(self.max_chars, 50, 100_000, 300)


def _default_scripts_enabled() -> bool:
    """ott-script（L3）默认开关：Windows 默认禁用（无 Landlock/Job Object 沙箱）。"""
    return sys.platform != "win32"


@dataclass
class OttConfig:
    """OTT 运行时参数（ADR-013 决策 4：由旧 registry 段收纳而来）。

    - cache_ttl_seconds：静态源后台复查间隔（ADR-016 B1；原 rule/script 条目缓存 TTL）
    - max_content_bytes：单条目内容上限（federation 传入沙箱）
    - scripts_enabled：L3 ott-script 沙箱开关
    - route_mirrors：智能路由的通用镜像/代理前缀列表（前缀 + 完整 URL，
      如 ``https://gh-proxy.com/`` + ``https://raw.githubusercontent.com/...``；
      与 manifest mirrors 不同——这是客户端侧全局候选，不随仓库声明）
    - route_probe_ttl_seconds：智能路由探测结果缓存 TTL（秒；TTL 内直接
      复用上次排序，不重复探测；默认 300s）
    """

    cache_ttl_seconds: int = 3600
    max_content_bytes: int = 1_048_576
    scripts_enabled: bool = field(default_factory=_default_scripts_enabled)
    route_mirrors: list[str] = field(default_factory=list)
    route_probe_ttl_seconds: int = 300

    def __post_init__(self) -> None:
        self.cache_ttl_seconds = finite_int(self.cache_ttl_seconds, 3600)
        if self.cache_ttl_seconds < 0:
            self.cache_ttl_seconds = 3600
        self.cache_ttl_seconds = min(self.cache_ttl_seconds, _MAX_TTL_SECONDS)
        self.max_content_bytes = finite_int(self.max_content_bytes, 1_048_576)
        if self.max_content_bytes < 0:
            self.max_content_bytes = 1_048_576
        # 上限本身被毒化成 10**30 时内容封顶形同虚设，封到 64MiB。
        self.max_content_bytes = min(self.max_content_bytes, 64 * 1024 * 1024)
        if not isinstance(self.scripts_enabled, bool):
            self.scripts_enabled = _default_scripts_enabled()
        self.route_mirrors = [
            m
            for m in self.route_mirrors
            if isinstance(m, str)
            and m
            and len(m) <= _MAX_URL_CHARS
            and m.startswith(("http://", "https://"))
        ][:100]
        if (
            not isinstance(self.route_probe_ttl_seconds, int)
            or self.route_probe_ttl_seconds < 1
        ):
            self.route_probe_ttl_seconds = 300
        self.route_probe_ttl_seconds = min(
            self.route_probe_ttl_seconds, _MAX_TTL_SECONDS
        )


@dataclass
class UpdateConfig:
    """OTA 更新检查配置（ADR-014 决策 6）。

    - enabled：是否启用更新检查
    - auto_check：启动后后台自动检查
    - check_interval_hours：自动检查间隔
    - channel：发布通道（stable / beta，预留）
    - mirrors：二进制下载镜像前缀列表（默认空，运行时填默认直链/镜像）
    """

    enabled: bool = True
    auto_check: bool = True
    check_interval_hours: int = 24
    channel: str = "stable"
    mirrors: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            self.enabled = True
        if not isinstance(self.auto_check, bool):
            self.auto_check = True
        if (
            not isinstance(self.check_interval_hours, int)
            or isinstance(self.check_interval_hours, bool)
            or self.check_interval_hours <= 0
        ):
            self.check_interval_hours = 24
        self.check_interval_hours = min(self.check_interval_hours, 24 * 366)
        if not isinstance(self.channel, str) or self.channel not in {"stable", "beta"}:
            self.channel = "stable"
        if not isinstance(self.mirrors, list):
            self.mirrors = []
        else:
            self.mirrors = [
                m
                for m in self.mirrors
                if isinstance(m, str) and m and len(m) <= _MAX_URL_CHARS
            ][:100]


@dataclass
class SourceRepoEntry:
    """单个源仓库订阅条目（OTT Repo 控制面）。"""

    url: str
    enabled: bool = True
    trust_state: str = "unverified"  # verified | pending | unverified | failed
    pinned_pubkey: str = ""
    refresh_ttl_seconds: int = 86400
    etag: str = ""
    added_at: str = ""
    # D2 订阅 tag 钉扎（ADR-416）：钉扎的 git ref（tag / 分支 / commit
    # SHA，单段）。空串 = 不钉扎，跟随订阅 URL 自带的 ref。仅
    # raw.githubusercontent.com 形态的 URL 可钉扎（见 ott_sdk.pinning）。
    pinned_ref: str = ""
    # TUF-lite（ADR-011 Phase 3.6）防回滚链参照：最近一次已接受 manifest 的
    # sha256（canonical JSON）。空串 = 未建立链（首次拉取/旧配置升级）。
    last_snapshot_hash: str = ""
    # ADR-464：订阅时从注册表 hub 携带的 IPFS 目录 CID（注册表声明的
    # 该 hub 仓库树 CID）。空串 = 未声明。只用于首次 manifest 拉取（拉取
    # 前尚无已缓存 manifest 可取 CID）；一旦拉到 manifest，即以 manifest
    # 自身声明的 CID 为准，条目拉取不走本字段（防旧树内容串味）。
    ipfs_cid: str = ""

    def __post_init__(self) -> None:
        if (
            not isinstance(self.url, str)
            or not self.url.strip()
            or len(self.url) > _MAX_URL_CHARS
        ):
            self.url = ""
        else:
            self.url = self.url.strip().rstrip("/")
        if not isinstance(self.enabled, bool):
            self.enabled = True
        # 合法状态集以 ott_sdk.trust 为单一事实源（Phase 3b-part2）。
        if not isinstance(self.trust_state, str) or (
            self.trust_state not in TRUST_STATES
        ):
            self.trust_state = "unverified"
        # 截断而非清空：超长公钥/快照哈希截断后校验必然失败
        # （fail-closed），清空反而降级为未验证放行。
        self.pinned_pubkey = _bounded_str(self.pinned_pubkey, _MAX_URL_CHARS)
        if (
            not isinstance(self.refresh_ttl_seconds, int)
            or isinstance(self.refresh_ttl_seconds, bool)
            or self.refresh_ttl_seconds <= 0
        ):
            self.refresh_ttl_seconds = 86400
        self.refresh_ttl_seconds = min(self.refresh_ttl_seconds, _MAX_TTL_SECONDS)
        self.etag = _bounded_str(self.etag, 1024)
        self.added_at = _bounded_str(self.added_at, 128)
        self.last_snapshot_hash = _bounded_str(self.last_snapshot_hash, 256)
        # ADR-464：非法 CID 一律落空串 = 未声明（防御口径，与 manifest
        # 归一化一致；注册表解析是严格口径，非法直接拒整份索引）。
        if not isinstance(self.ipfs_cid, str) or not is_valid_ipfs_cid(self.ipfs_cid):
            self.ipfs_cid = ""
        # 钉扎值只做语法校验（非法 → 空串 = 不钉扎）：URL 形态是否可钉扎
        # 由 set_source_repo_pinned_ref 在写入时判定，配置加载不丢弃。
        if not isinstance(self.pinned_ref, str) or not is_valid_repo_ref(
            self.pinned_ref
        ):
            self.pinned_ref = ""


@dataclass
class SourceReposConfig:
    """多 authority 源仓库订阅列表（OTT Repo 控制面）。"""

    repos: list[SourceRepoEntry] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.repos, list):
            self.repos = []
        self.repos = [r for r in self.repos if isinstance(r, SourceRepoEntry)][
            :_MAX_LIST_ITEMS
        ]

    @property
    def enabled_repos(self) -> list[SourceRepoEntry]:
        return [r for r in self.repos if r.enabled and r.url]


@dataclass
class SourceRefreshOverridesConfig:
    """用户 per-source 刷新间隔覆盖（authority → {mode, interval_seconds}）。

    优先级链：用户覆盖 > manifest 声明（未来） > 客户端推断。
    """

    overrides: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.overrides, dict):
            self.overrides = {}
            return
        cleaned: dict[str, dict] = {}
        for authority, ov in self.overrides.items():
            if len(cleaned) >= _MAX_LIST_ITEMS:
                break
            if (
                not isinstance(authority, str)
                or not authority
                or len(authority) > _MAX_URL_CHARS
                or not isinstance(ov, dict)
            ):
                continue
            mode = ov.get("mode")
            if mode not in ("static", "interval", "on_demand"):
                continue
            interval = ov.get("interval_seconds", 0)
            if not isinstance(interval, int) or isinstance(interval, bool):
                continue
            interval = min(max(interval, 0), _MAX_TTL_SECONDS)
            cleaned[authority] = {
                "mode": mode,
                **({"interval_seconds": interval} if interval > 0 else {}),
            }
        self.overrides = cleaned

    def __eq__(self, other: object) -> bool:
        """与空 dict 可比（`cfg.source_refresh_overrides == {}` 在空覆盖时成立）。"""
        if isinstance(other, dict):
            return self.overrides == other
        if isinstance(other, SourceRefreshOverridesConfig):
            return self.overrides == other.overrides
        return NotImplemented


@dataclass
class TextSessionConfig:
    """载文会话配置。"""

    small_file_threshold: int = 100_000
    full_shuffle_threshold: int = 1_000_000

    def __post_init__(self) -> None:
        self.small_file_threshold = finite_int(self.small_file_threshold, 100_000)
        if self.small_file_threshold < 0:
            self.small_file_threshold = 100_000
        self.small_file_threshold = min(self.small_file_threshold, 10**10)
        self.full_shuffle_threshold = finite_int(self.full_shuffle_threshold, 1_000_000)
        if self.full_shuffle_threshold < 0:
            self.full_shuffle_threshold = 1_000_000
        self.full_shuffle_threshold = min(self.full_shuffle_threshold, 10**10)


@dataclass
class TypingConfig:
    """打字统计配置（ADR-145）。

    - chord_mode_enabled：和弦模式开关。开启后一次提交按实际提交字符数
      计逻辑击键，多个物理按键组成的和弦不再逐个物理键累加。
    - penalized_speed_enabled：错一罚五开关（ADR-147）。开启后速度
      改用有效字数（已打字数 - 错字数 × 5，最低为 0）计算，默认关，
      因开启会改变现有速度体验、旧分数不可比。
    """

    chord_mode_enabled: bool = False
    penalized_speed_enabled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.chord_mode_enabled, bool):
            self.chord_mode_enabled = False
        if not isinstance(self.penalized_speed_enabled, bool):
            self.penalized_speed_enabled = False


@dataclass
class ScoreTextConfig:
    """可复制成绩文本配置（ADR-148，fork a732bb1）。

    enabled_optional_items：成绩文本中开启的可选项键，默认全部开启；
    非法/重复键在 __post_init__ 中清洗掉。
    slow_chars_limit：慢字词最多显示条数，默认 10，钳制 1–10。
    """

    enabled_optional_items: list[str] = field(
        default_factory=lambda: list(SCORE_TEXT_OPTIONAL_KEYS)
    )
    slow_chars_limit: int = 10

    def __post_init__(self) -> None:
        allowed = set(SCORE_TEXT_OPTIONAL_KEYS)
        seen: set[str] = set()
        cleaned: list[str] = []
        if isinstance(self.enabled_optional_items, list):
            for item in self.enabled_optional_items:
                if isinstance(item, str) and item in allowed and item not in seen:
                    cleaned.append(item)
                    seen.add(item)
        else:
            cleaned = list(SCORE_TEXT_OPTIONAL_KEYS)
        self.enabled_optional_items = cleaned
        self.slow_chars_limit = clamp_finite_int(self.slow_chars_limit, 1, 10, 10)


@dataclass
class WeakPracticeConfig:
    """薄弱字练习生成参数（Phase 5-part5，见 ADR-124；种子见 ADR-125）。

    与 QML 参数面板范围一致：字数 1–50、每字遍数 1–20、每行字数
    5–100；__post_init__ 钳制到范围内，越界旧配置读回时不抛错、
    不静默回默认值，而是贴到最近边界。种子 seed：-1 表示每次随机
    （后端 Random(None)），>= 0 表示固定种子（同一种子同字集恒得
    同一材料）；任何负值读回时统一归一为 -1，上限钳到 int64（ADR-708；Random
    接受任意非负整数，QML 面板只开放 0–999999 的常用范围）。
    加权遍数 weighted_repetitions（Phase 5-part9，见 ADR-128）：
    False 为每字等遍数（默认），True 为按错误率加权遍数；非法类型
    读回时回 False，不抛错。
    """

    char_count: int = 10
    repetitions_per_char: int = 5
    line_length: int = 20
    seed: int = -1
    weighted_repetitions: bool = False

    def __post_init__(self) -> None:
        self.char_count = clamp_finite_int(self.char_count, 1, 50, 10)
        self.repetitions_per_char = clamp_finite_int(
            self.repetitions_per_char, 1, 20, 5
        )
        self.line_length = clamp_finite_int(self.line_length, 5, 100, 20)
        self.seed = finite_int(self.seed, -1)
        if self.seed < 0:
            self.seed = -1
        self.seed = min(self.seed, 2**63 - 1)


@dataclass
class RuntimeConfig:
    """运行时配置，从 JSON 文件加载（schema_version=2，ADR-013 决策 3/4）。"""

    SCHEMA_VERSION: ClassVar[int] = 2

    # v1 顶层特征键：v2 schema 中不存在。用于迁移触发判断——即使配置被
    # 意外 stamp 成 schema_version=2（如 _save_to_file 合并未知字段保留了
    # base_url/registry），只要残留 v1 特征键就补跑迁移（自愈，迁移幂等）。
    V1_LEGACY_KEYS: ClassVar[tuple[str, ...]] = ("base_url", "api_timeout", "registry")

    typing_history_max_records: int = 2000  # 打字历史最多保留条数
    blocked_content_hashes: list[str] = field(default_factory=list)

    text_source_config: TextSourceConfig = field(default_factory=TextSourceConfig)
    wenlai: WenlaiConfig = field(default_factory=WenlaiConfig)
    ott: OttConfig = field(default_factory=OttConfig)
    update: UpdateConfig = field(default_factory=UpdateConfig)
    source_repos: SourceReposConfig = field(default_factory=SourceReposConfig)
    source_refresh_overrides: SourceRefreshOverridesConfig = field(
        default_factory=SourceRefreshOverridesConfig
    )
    ai: AiConfig = field(default_factory=AiConfig)
    text_session: TextSessionConfig = field(default_factory=TextSessionConfig)
    typing: TypingConfig = field(default_factory=TypingConfig)
    score_text: ScoreTextConfig = field(default_factory=ScoreTextConfig)
    weak_practice: WeakPracticeConfig = field(default_factory=WeakPracticeConfig)
    ui: dict[str, Any] = field(
        default_factory=dict
    )  # UI 配置（主题/外观等），RinUI 通过桥写入
    _config_path: str | None = field(default=None, repr=False)
    # ui 字段是否被本实例（RuntimeConfig.update_ui_config）修改过。
    # 不参与序列化/比较：RinUI AppUIConfigManager 运行期直写 config.json 的
    # ui 字段，RuntimeConfig 保存时若本标志为 False 则沿用磁盘值，避免用
    # 启动时快照覆盖运行期主题切换等变更。
    _ui_dirty: bool = field(default=False, repr=False, compare=False)
    # 加载时（或上次成功保存时）本实例所见的配置 dict 快照，
    # _save_to_file 三方合并的 baseline（ADR-678）。None 表示
    # 无基线（新建默认配置首次落盘），整份写入。
    _baseline_data: dict | None = field(default=None, repr=False, compare=False)
    # ADR-684：上次 _save_to_file 是否失败待重试。内存状态本身即
    # 暂存（baseline/_ui_dirty 失败时不推进，下次保存三方合并
    # 仍正确），缺的只是退出前 flush 的触发标志。
    _save_pending: bool = field(default=False, repr=False, compare=False)
    # ADR-750：磁盘配置 schema_version 高于本版（降级运行 / 双机
    # 同步一台已升级）时记下未来版本号，本实例只读降级——不迁移、
    # 不写回、保存拒绝，绝不把新版配置降级改写销毁新字段。
    _future_schema_version: int | None = field(default=None, repr=False, compare=False)

    @classmethod
    def _future_schema(cls, data: Any) -> int | None:
        """磁盘配置的未来 schema_version（ADR-750），非未来返回 None。

        只认真 int（bool 是 int 子类、True==1 不算；float/str 维持
        既有迁移/清洗口径）。未来版配置的字段语义本版不懂，
        迁移逻辑按 v1 处理会删条目、降版本号写回——实测远程
        text_sources 条目与 registry 段被销毁。
        """
        if not isinstance(data, dict):
            return None
        version = data.get("schema_version")
        if type(version) is int and version > cls.SCHEMA_VERSION:
            return version
        return None

    @classmethod
    def _needs_v1_migration(cls, data: Any) -> bool:
        """是否需要对配置执行 v1→v2 迁移。

        - 非 dict / 缺 schema_version / schema_version 低于当前版本 → 迁移
        - schema_version 高于当前版本（未来版，ADR-750）→ 不迁移、
          不写回，只读降级（见 _future_schema）
        - schema_version 已是 v2 但残留 v1 特征键（base_url/api_timeout/registry）
          → 迁移（自愈：被 _save_to_file 合并未知字段污染的历史配置）
        - 干净 v2 → False（幂等：不再触发）
        """
        if not isinstance(data, dict):
            return True
        if cls._future_schema(data) is not None:
            return False
        if data.get("schema_version") != cls.SCHEMA_VERSION:
            return True
        return any(k in data for k in cls.V1_LEGACY_KEYS)

    @classmethod
    def load_from_file(cls, config_path: str | None = None) -> "RuntimeConfig":
        if config_path is None:
            config_path = str(user_config_path())

        if os.path.exists(config_path):
            try:
                with open_regular_file(config_path, encoding="utf-8") as f:
                    data = bounded_json_load(f)
            except (json.JSONDecodeError, FileTooLargeError, UnicodeDecodeError):
                # ADR-673：先隔离损坏原件，再写默认配置，不销毁可修复数据
                quarantine_corrupt_file(config_path)
                log_error(f"[RuntimeConfig] 配置文件损坏，使用默认配置: {config_path}")
                config = cls(_config_path=config_path)
                config._ensure_builtin_default_repo()
                config._ensure_builtin_default_text_sources()
                config._ensure_valid_text_source_default()
                config._save_to_file()
                return config
            except OSError:
                log_error(
                    f"[RuntimeConfig] 配置文件不可读，使用默认配置: {config_path}"
                )
                config = cls(_config_path=config_path)
                config._ensure_builtin_default_repo()
                config._ensure_builtin_default_text_sources()
                config._ensure_valid_text_source_default()
                return config

            if not isinstance(data, dict):
                quarantine_corrupt_file(config_path)  # ADR-673 形状非法
            future = cls._future_schema(data)
            if future is not None:
                # ADR-750：未来版配置只读降级——已知字段尽力加载，
                # 不迁移、不清理、不播种写回，文件逐字不动；本会话
                # 设置改动不落盘（_save_to_file 拒绝），升级回新版
                # 后原配置完好。内存补内置来源保证本会话可用。
                log_error(
                    f"[RuntimeConfig] 配置 schema_version={future} 高于本版 "
                    f"{cls.SCHEMA_VERSION}，只读降级不改写: {config_path}"
                )
                config = cls._from_dict(data)
                config._config_path = config_path
                config._future_schema_version = future
                config._baseline_data = copy.deepcopy(config._to_dict())
                if not config.source_repos.repos:
                    config._ensure_builtin_default_repo()
                if not config.text_source_config.sources:
                    config._ensure_builtin_default_text_sources()
                config._ensure_valid_text_source_default()
                return config
            if cls._needs_v1_migration(data):
                # v1（缺 schema_version 或残留 v1 特征键）→ 幂等迁移并写回；
                # 已是干净 v2 直接加载。
                raw = data if isinstance(data, dict) else {}
                had_repos = bool(raw.get("source_repos"))
                migrated = cls._migrate_legacy_v1(raw)
                cls._write_migrated(config_path, migrated)
                data = migrated

                config = cls._from_dict(data)
                config._config_path = config_path  # 先绑定路径，后续 save 写入目标文件
                # baseline 取规范化 _to_dict：未知字段不在其中，
                # 保存时从磁盘保留，不会被误判为本实例删键（ADR-678）
                config._baseline_data = copy.deepcopy(config._to_dict())
                # ADR-708：清洗改掉的毒化值要写回自愈——baseline
                # 记磁盘原值，合并才把清洗结果当本实例改动落盘，
                # 而非当外部改动保留毒化值。
                if "default_text_source_key" in data and not isinstance(
                    data.get("default_text_source_key"), str
                ):
                    config._baseline_data["default_text_source_key"] = copy.deepcopy(
                        data.get("default_text_source_key")
                    )
                seeded_text_sources = config._ensure_builtin_default_text_sources()
                default_changed = config._ensure_valid_text_source_default()
                if had_repos and not config.source_repos.repos:
                    # 原有「清空后重新 ensure_builtin」语义：v1 有订阅但迁移
                    # （example.org 占位清理）后全部被移除 → 补默认订阅并持久化，
                    # 避免下次启动读空订阅丢失默认源。
                    config._ensure_builtin_default_repo()
                    config._save_to_file()
                elif "source_repos" not in data:
                    # 全新/极简 v1 配置无 source_repos 键 → 补默认订阅（与 v2 路径一致）
                    config._ensure_builtin_default_repo()
                    config._save_to_file()
                elif seeded_text_sources or default_changed:
                    config._save_to_file()
                return config

            config = cls._from_dict(data)
            config._config_path = config_path
            config._baseline_data = copy.deepcopy(config._to_dict())
            if "default_text_source_key" in data and not isinstance(
                data.get("default_text_source_key"), str
            ):
                config._baseline_data["default_text_source_key"] = copy.deepcopy(
                    data.get("default_text_source_key")
                )
            # 占位订阅清理：每次加载都执行（不依赖 v1→v2 schema 迁移）。
            # 干净 v2 配置残留的 example.org 占位同样需要清理（2026-08-13 实测：
            # 配置被旧版 _save_to_file 合并未知字段污染后，仅凭 schema_version
            # 判断迁移无法自愈）。清理后若清空全部订阅 → 补默认订阅并持久化。
            if config._cleanup_stale_subscriptions():
                if not config.source_repos.repos:
                    config._ensure_builtin_default_repo()
                config._save_to_file()
            if "source_repos" not in data:
                config._ensure_builtin_default_repo()
            # 干净 v2 配置的空 dict 是用户可表达的“暂不配置本地来源”，不覆盖。
            # 缺字段或显式 null/非 dict 属于不完整/损坏配置，才补默认来源。
            text_sources_data = data.get("text_sources")
            seeded_text_sources = False
            if "text_sources" not in data or not isinstance(text_sources_data, dict):
                seeded_text_sources = config._ensure_builtin_default_text_sources()
            elif text_sources_data and not config.text_source_config.sources:
                # 外层 dict 非空但所有条目均非法时，不能静默进入无来源空白页。
                seeded_text_sources = config._ensure_builtin_default_text_sources()
            default_changed = config._ensure_valid_text_source_default()
            # ADR-708：default_key 毒化被清洗时即使无其他变更也
            # 落盘自愈，不让毒化值在文件里驻留。
            poison_cleaned = "default_text_source_key" in data and not isinstance(
                data.get("default_text_source_key"), str
            )
            if seeded_text_sources or default_changed or poison_cleaned:
                config._save_to_file()
            return config

        else:
            config = cls(_config_path=config_path)
            config._ensure_builtin_default_repo()
            config._ensure_builtin_default_text_sources()
            config._ensure_valid_text_source_default()

        return config

    def _cleanup_stale_subscriptions(self) -> bool:
        """移除测试/占位订阅（URL 含 example.org）并持久化。

        每次加载都执行（不依赖 v1→v2 schema 迁移）：干净 v2 配置也可能
        残留 example.org 占位（如历史版本 _save_to_file 合并未知字段写入，
        2026-08-13 实测）。返回是否发生了清理。
        """
        stale = [r for r in self.source_repos.repos if "example.org" in r.url]
        if not stale:
            return False
        for r in stale:
            self.remove_source_repo(r.url)
        return True

    @classmethod
    def _migrate_legacy_v1(cls, raw_data: dict) -> dict:
        """v1 → v2 幂等迁移（纯函数，不写盘）。

        只处理旧 v1 结构（ADR-013 决策 3/4/6，Phase 0）：
        - 删除 `base_url`、`api_timeout`
        - 删除 `registry.primary_url` / `registry.mirror_url`
        - `registry.{cache_ttl_seconds, max_content_bytes, scripts_enabled}`
          保值迁移到新顶级段 `ott`
        - `text_sources`：丢弃 server/registry 条目与
          `loader`/`leaderboard_mode`/`source_type`/`has_ranking` 键；
          本地条目重写为 `{label, local_path}`
        - `font_config.json` 折叠进 `ui.reader_font_path`（文件保留不删）
        - 移除 URL 含 `example.org` 的 `source_repos` 占位订阅
        - stamp `"schema_version": 2`
        """
        data = dict(raw_data)

        # 删除 server 耦合字段
        data.pop("base_url", None)
        data.pop("api_timeout", None)

        # registry 段：primary_url/mirror_url 删除，运行时参数收纳到新顶级段 ott
        registry = data.get("registry")
        if isinstance(registry, dict):
            ott: dict[str, Any] = {}
            if registry.get("cache_ttl_seconds") is not None:
                ott["cache_ttl_seconds"] = cls._safe_int(
                    registry.get("cache_ttl_seconds"), 3600
                )
            if registry.get("max_content_bytes") is not None:
                ott["max_content_bytes"] = cls._safe_int(
                    registry.get("max_content_bytes"), 1_048_576
                )
            if registry.get("scripts_enabled") is not None:
                ott["scripts_enabled"] = cls._safe_bool(
                    registry.get("scripts_enabled"), _default_scripts_enabled()
                )
            if ott:
                data["ott"] = ott
        data.pop("registry", None)

        # text_sources：丢弃 server/registry 条目与 legacy 字段，
        # 本地条目重写为 {label, local_path}（保留 local_path）
        sources = data.get("text_sources")
        if isinstance(sources, dict):
            rewritten: dict[str, Any] = {}
            for key, source in sources.items():
                if not isinstance(source, dict):
                    continue
                loader = source.get("loader")
                source_type = source.get("source_type")
                if loader in ("remote_api", "registry") or source_type in (
                    "network",
                    "registry",
                ):
                    continue  # server/registry 条目整体丢弃
                local_path = source.get("local_path")
                if not isinstance(local_path, str) or not local_path:
                    continue  # v2 仅本地文件来源，无路径条目无意义
                rewritten[key] = {
                    "label": source.get("label", key),
                    "local_path": local_path,
                }
            if rewritten:
                data["text_sources"] = rewritten
            else:
                data.pop("text_sources", None)

        # font_config.json 折叠（仅当 ui.reader_font_path 为空；文件保留不删）
        cls._merge_font_config(data)

        # example.org 占位订阅清理（原 _cleanup_stale_subscriptions 逻辑并入迁移）
        source_repos = data.get("source_repos")
        if isinstance(source_repos, list):
            kept = [
                r
                for r in source_repos
                if isinstance(r, dict)
                and isinstance(r.get("url"), str)
                and "example.org" not in r["url"]
            ]
            data["source_repos"] = kept

        # stamp
        data["schema_version"] = cls.SCHEMA_VERSION
        return data

    @classmethod
    def _merge_font_config(cls, data: dict) -> None:
        """font_config.json 折叠：reader_font_path 合并进 ui.reader_font_path。

        仅当 `~/.config/typetype/font_config.json`（跨平台用 user_config_dir()）
        存在且 `ui.reader_font_path` 为空时生效；font_config.json 本身保留不动。
        """
        try:
            font_cfg_path = user_config_dir() / "font_config.json"
            if not font_cfg_path.exists():
                return
            font_cfg = bounded_json_loads(
                read_text_limited(font_cfg_path, MAX_LOCAL_JSON_BYTES)
            )
        except (OSError, json.JSONDecodeError):
            return
        # ADR-712：font_config.json 顶层非 dict（list/str/数字/bool）
        # 此前 .get 裸崩 AttributeError 穿透 v1 迁移打崩启动；
        # reader_font_path 走路径身份清洗（超界拒绝不截断）。
        if not isinstance(font_cfg, dict):
            return
        reader_font_path = clean_local_path(font_cfg.get("reader_font_path"))
        if not reader_font_path:
            return
        ui = data.get("ui")
        if not isinstance(ui, dict):
            ui = {}
        if clean_local_path(ui.get("reader_font_path")):
            return  # ui.reader_font_path 已有合法值，不覆盖
        ui["reader_font_path"] = reader_font_path
        data["ui"] = ui

    @staticmethod
    def _write_migrated(config_path: str, data: dict) -> None:
        """迁移后的 v2 配置写回磁盘（文件锁 + 原子写，复用 _save_to_file 思路）。"""
        target_path = Path(config_path)
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            text = json.dumps(data, ensure_ascii=False, indent=4) + "\n"
            with _config_lock(target_path) as resolved:
                staged = stage_bytes(resolved, text.encode("utf-8"), mode=0o600)
                commit_staged(staged, resolved, mode=0o600)
        except Exception as e:
            log_error(f"[RuntimeConfig] 迁移后写回配置失败：{e}")

    def _ensure_builtin_default_repo(self) -> None:
        if self.source_repos.repos:
            return
        self.source_repos.repos.append(
            SourceRepoEntry(url=builtin_ott_repo_url(), enabled=True)
        )
        # 默认订阅 hub（开箱即用）；离线兜底仍由 builtin 提供
        self.source_repos.repos.append(
            SourceRepoEntry(url=default_ott_hub_url(), enabled=True)
        )

    @staticmethod
    def _builtin_text_sources() -> dict[str, "TextSourceEntry"]:
        """内置本地文本源（首次启动/空配置时用于兜底，与 docs/reference/config.md 一致）。"""
        return {
            "builtin_demo": TextSourceEntry(
                key="builtin_demo",
                label="本地示例",
                local_path="resources/texts/builtin_demo.txt",
            ),
            "fst_500": TextSourceEntry(
                key="fst_500",
                label="前五百",
                local_path="resources/texts/前五百.txt",
            ),
            "mid_500": TextSourceEntry(
                key="mid_500",
                label="中五百",
                local_path="resources/texts/中五百.txt",
            ),
            "lst_500": TextSourceEntry(
                key="lst_500",
                label="后五百",
                local_path="resources/texts/后五百.txt",
            ),
            "essential_single_char": TextSourceEntry(
                key="essential_single_char",
                label="打词必备单字",
                local_path="resources/texts/打词必备单字.txt",
            ),
        }

    def _ensure_builtin_default_text_sources(self) -> bool:
        """如果当前没有任何本地文本来源，补入内置五组并返回是否变更。

        与 ``_ensure_builtin_default_repo`` 一样属于配置自愈：防止旧版本/迁移
        生成的空 ``text_sources`` 在启动自动载文时触发“未知文本来源()”。
        """
        if self.text_source_config.sources:
            return False
        self.text_source_config.sources.update(self._builtin_text_sources())
        if not self.text_source_config.default_key:
            self.text_source_config.default_key = "builtin_demo"
        return True

    def _ensure_valid_text_source_default(self) -> bool:
        """修复孤立默认 key；不把空来源表强行变成内置来源表。"""
        sources = self.text_source_config.sources
        if not sources:
            if self.text_source_config.default_key != "":
                self.text_source_config.default_key = ""
                return True
            return False
        if not isinstance(self.text_source_config.default_key, str) or (
            self.text_source_config.default_key not in sources
        ):
            self.text_source_config.default_key = next(iter(sources))
            return True
        return False

    @classmethod
    def _fresh_with_builtin(cls) -> "RuntimeConfig":
        config = cls()
        config._ensure_builtin_default_repo()
        config._ensure_builtin_default_text_sources()
        return config

    @classmethod
    def ensure_user_config_exists(cls) -> str:
        """Ensure the writable user config exists and return its path.

        Generates from dataclass defaults if the user config does not exist.
        The dataclass is the single source of truth for default values.
        """
        target = user_config_path()
        if target.exists():
            cls._ensure_config_sections(target)
            return str(target)

        # ADR-749：配置根不可写（只读文件系统/磁盘满/权限）时
        # 首次启动不得裸崩——降级为内存默认配置（load_from_file
        # 对缺失文件本就走默认），保存走既有 _save_pending 重试，
        # 环境恢复后下次保存自然落盘。
        try:
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_write_text(
                target,
                json.dumps(
                    cls._fresh_with_builtin()._to_dict(),
                    ensure_ascii=False,
                    indent=4,
                ),
                mode=0o600,
            )
        except OSError as exc:
            log_error(
                f"[RuntimeConfig] 用户配置不可写，使用内存默认配置: {target} ({exc})"
            )
        return str(target)

    @staticmethod
    def _replace_config_text(target: Path, text: str) -> None:
        """持锁原子替换配置文本（ADR-656）。

        此前两处先 ``open("w")`` 截断目标再加锁——锁形同虚设，
        并发读者看到空文件、写一半崩溃配置即丢（下次启动按
        损坏处理、回退默认）。改为旁路锁文件持锁（ADR-678）
        → staged 唯一临时文件写好 fsync → commit 原子 replace，
        锁一直持有到 replace 落盘。
        """
        with _config_lock(target) as resolved:
            staged = stage_bytes(resolved, text.encode("utf-8"), mode=0o600)
            commit_staged(staged, resolved, mode=0o600)

    @classmethod
    def _ensure_config_sections(cls, target: Path) -> None:
        """Merge any top-level sections from defaults that the user config lacks.

        v1（缺 schema_version）配置先跑幂等迁移，再合并缺省段，保证
        schema_version 的 stamp 只由迁移逻辑产生。Handles corrupted JSON
        gracefully by regenerating from defaults. Uses file lock to prevent
        concurrent write conflicts.
        """
        try:
            data = bounded_json_loads(read_text_limited(target, MAX_LOCAL_JSON_BYTES))
        except (json.JSONDecodeError, FileTooLargeError, UnicodeDecodeError):
            quarantine_corrupt_file(target)  # ADR-673
            log_error(f"[RuntimeConfig] 配置文件损坏，重新生成: {target}")
            data = cls._fresh_with_builtin()._to_dict()
            try:
                cls._replace_config_text(
                    target, json.dumps(data, ensure_ascii=False, indent=4)
                )
            except OSError:
                log_error(f"[RuntimeConfig] 写入配置文件失败：{target}")
            return
        except OSError:
            log_error(f"[RuntimeConfig] 配置文件不可读，跳过补全: {target}")
            return

        if not isinstance(data, dict):
            quarantine_corrupt_file(target)  # ADR-673 形状非法
        if cls._future_schema(data) is not None:
            # ADR-750：未来版配置不补段、不迁移，逐字不动。
            log_error(f"[RuntimeConfig] 配置为未来 schema_version，跳过补全: {target}")
            return
        if cls._needs_v1_migration(data):
            data = cls._migrate_legacy_v1(data if isinstance(data, dict) else {})

        defaults = cls._fresh_with_builtin()._to_dict()
        changed = False
        # text_sources/default key 需要按用户现有来源表单独合并；直接把默认
        # builtin_demo 写入一个已有自定义来源表，会制造孤立 default key。
        missing = {
            k: v
            for k, v in defaults.items()
            if k not in data and k not in {"text_sources", "default_text_source_key"}
        }
        if missing:
            data.update(missing)
            changed = True

        text_sources = data.get("text_sources")
        if "text_sources" not in data or not isinstance(text_sources, dict):
            data["text_sources"] = defaults["text_sources"]
            data["default_text_source_key"] = defaults["default_text_source_key"]
            changed = True
        elif text_sources:
            valid_text_sources = {
                key: value
                for key, value in text_sources.items()
                if isinstance(key, str) and isinstance(value, dict)
            }
            if not valid_text_sources:
                data["text_sources"] = defaults["text_sources"]
                data["default_text_source_key"] = defaults["default_text_source_key"]
                changed = True
                text_sources = data["text_sources"]
            elif len(valid_text_sources) != len(text_sources):
                data["text_sources"] = valid_text_sources
                text_sources = valid_text_sources
                changed = True
            default_key = data.get("default_text_source_key")
            if not isinstance(default_key, str) or default_key not in text_sources:
                data["default_text_source_key"] = next(iter(text_sources))
                changed = True
        elif "default_text_source_key" not in data or not isinstance(
            data["default_text_source_key"], str
        ):
            data["default_text_source_key"] = ""
            changed = True

        if changed:
            try:
                cls._replace_config_text(
                    target, json.dumps(data, ensure_ascii=False, indent=4)
                )
            except OSError:
                log_error(f"[RuntimeConfig] 合并配置字段失败：{target}")

    @classmethod
    def _from_dict(cls, data: dict) -> "RuntimeConfig":
        sources_data = data.get("text_sources", {})
        if not isinstance(sources_data, dict):
            sources_data = {}
        sources = {}
        default_key = ""

        for key, source_data in sources_data.items():
            if len(sources) >= _MAX_LIST_ITEMS:
                break
            if (
                not isinstance(key, str)
                or not key
                or len(key) > _MAX_LABEL_CHARS
                or not isinstance(source_data, dict)
            ):
                continue
            label = source_data.get("label", key)
            sources[key] = TextSourceEntry.from_dict(
                key=key,
                label=label if isinstance(label, str) and label else key,
                data=source_data,
            )
            if not default_key:
                default_key = key

        raw_default_key = data.get("default_text_source_key", default_key)
        text_source_config = TextSourceConfig(
            default_key=raw_default_key
            if isinstance(raw_default_key, str)
            and len(raw_default_key) <= _MAX_LABEL_CHARS
            else default_key,
            sources=sources,
        )
        wenlai_data = data.get("wenlai", {})
        if not isinstance(wenlai_data, dict):
            wenlai_data = {}
        wenlai = WenlaiConfig(
            base_url=cls._safe_str(
                wenlai_data.get("base_url"),
                "https://qingfawen.fcxxz.com",
                allow_empty=False,
            ),
            length=cls._safe_int(wenlai_data.get("length"), 0),
            difficulty_level=cls._safe_int(wenlai_data.get("difficulty_level"), 0),
            category=cls._safe_str(wenlai_data.get("category"), ""),
            segment_mode=cls._safe_str(wenlai_data.get("segment_mode"), "manual"),
            strict_length=cls._safe_bool(wenlai_data.get("strict_length"), False),
            username=cls._safe_str(wenlai_data.get("username"), ""),
            display_name=cls._safe_str(wenlai_data.get("display_name"), ""),
            user_id=cls._safe_int(wenlai_data.get("user_id"), 0),
        )

        ott_data = data.get("ott", {})
        if not isinstance(ott_data, dict):
            ott_data = {}
        ott = OttConfig(
            cache_ttl_seconds=cls._safe_int(ott_data.get("cache_ttl_seconds"), 3600),
            max_content_bytes=cls._safe_int(
                ott_data.get("max_content_bytes"), 1_048_576
            ),
            scripts_enabled=cls._safe_bool(
                ott_data.get("scripts_enabled"), _default_scripts_enabled()
            ),
            route_mirrors=[
                m for m in ott_data.get("route_mirrors", []) if isinstance(m, str) and m
            ]
            if isinstance(ott_data.get("route_mirrors"), list)
            else [],
            route_probe_ttl_seconds=cls._safe_int(
                ott_data.get("route_probe_ttl_seconds"), 300
            ),
        )

        update_data = data.get("update", {})
        if not isinstance(update_data, dict):
            update_data = {}
        raw_mirrors = update_data.get("mirrors")
        update = UpdateConfig(
            enabled=cls._safe_bool(update_data.get("enabled"), True),
            auto_check=cls._safe_bool(update_data.get("auto_check"), True),
            check_interval_hours=cls._safe_int(
                update_data.get("check_interval_hours"), 24
            ),
            channel=cls._safe_str(update_data.get("channel"), "stable"),
            mirrors=[m for m in raw_mirrors if isinstance(m, str) and m]
            if isinstance(raw_mirrors, list)
            else [],
        )

        # 解析 source_repos（v2：纯订阅列表，无 primary_url 迁移）
        source_repos = cls._parse_source_repos(data.get("source_repos"))

        # 解析用户 per-source 刷新间隔覆盖（容错：非 dict / 非法 mode / 非 int 秒数 → 丢弃该条目）
        overrides: dict[str, dict] = {}
        raw_overrides = data.get("source_refresh_overrides")
        if isinstance(raw_overrides, dict):
            for authority, ov in raw_overrides.items():
                if not isinstance(authority, str) or not isinstance(ov, dict):
                    continue
                mode = ov.get("mode")
                if mode not in ("static", "interval", "on_demand"):
                    continue
                interval = ov.get("interval_seconds", 0)
                if not isinstance(interval, int) or isinstance(interval, bool):
                    continue  # 非 int 秒数 → 丢弃该条目（不静默强制转换）
                overrides[authority] = {
                    "mode": mode,
                    **({"interval_seconds": interval} if interval > 0 else {}),
                }
        source_refresh_overrides = SourceRefreshOverridesConfig(overrides=overrides)

        ts_data = data.get("text_session", {})
        if not isinstance(ts_data, dict):
            ts_data = {}
        text_session = TextSessionConfig(
            small_file_threshold=cls._safe_int(
                ts_data.get("small_file_threshold"), 100_000
            ),
            full_shuffle_threshold=cls._safe_int(
                ts_data.get("full_shuffle_threshold"), 1_000_000
            ),
        )

        typing_data = data.get("typing", {})
        if not isinstance(typing_data, dict):
            typing_data = {}
        typing_cfg = TypingConfig(
            chord_mode_enabled=cls._safe_bool(
                typing_data.get("chord_mode_enabled"), False
            ),
            penalized_speed_enabled=cls._safe_bool(
                typing_data.get("penalized_speed_enabled"), False
            ),
        )

        score_text_data = data.get("score_text", {})
        if not isinstance(score_text_data, dict):
            score_text_data = {}
        score_text = ScoreTextConfig(
            enabled_optional_items=score_text_data.get(
                "enabled_optional_items", list(SCORE_TEXT_OPTIONAL_KEYS)
            ),
            slow_chars_limit=cls._safe_int(score_text_data.get("slow_chars_limit"), 10),
        )

        wp_data = data.get("weak_practice", {})
        if not isinstance(wp_data, dict):
            wp_data = {}
        weak_practice = WeakPracticeConfig(
            char_count=cls._safe_int(wp_data.get("char_count"), 10),
            repetitions_per_char=cls._safe_int(wp_data.get("repetitions_per_char"), 5),
            line_length=cls._safe_int(wp_data.get("line_length"), 20),
            seed=cls._safe_int(wp_data.get("seed"), -1),
            weighted_repetitions=(
                wp_data.get("weighted_repetitions")
                if isinstance(wp_data.get("weighted_repetitions"), bool)
                else False
            ),
        )

        ai_data = data.get("ai", {})
        if not isinstance(ai_data, dict):
            ai_data = {}
        ai = AiConfig(
            provider=cls._safe_str(ai_data.get("provider"), "deepseek"),
            base_url=cls._safe_str(ai_data.get("base_url"), ""),
            model=cls._safe_str(ai_data.get("model"), ""),
            api_format=cls._safe_str(ai_data.get("api_format"), "openai_chat"),
            timeout=cls._safe_float(ai_data.get("timeout"), 30.0),
            max_chars=cls._safe_int(ai_data.get("max_chars"), 300),
        )

        # ADR-712/713：ui 未知键有界保留（前向兼容），毒化键
        # 丢弃自愈，合法值逐字不变（clean_ui_section 单点）。
        ui_data = clean_ui_section(data.get("ui", {}))

        raw_blocked = data.get("blocked_content_hashes")
        blocked_content_hashes = (
            [h for h in raw_blocked if isinstance(h, str) and h and len(h) <= 256][
                :10_000
            ]
            if isinstance(raw_blocked, list)
            else []
        )
        return cls(
            typing_history_max_records=clamp_finite_int(
                data.get("typing_history_max_records"), 100, 100_000, 2000
            ),
            blocked_content_hashes=blocked_content_hashes,
            text_source_config=text_source_config,
            wenlai=wenlai,
            ott=ott,
            update=update,
            source_repos=source_repos,
            source_refresh_overrides=source_refresh_overrides,
            ai=ai,
            text_session=text_session,
            typing=typing_cfg,
            score_text=score_text,
            weak_practice=weak_practice,
            ui=ui_data,
        )

    @classmethod
    def _parse_source_repos(cls, raw: Any) -> SourceReposConfig:
        """从 JSON 解析 source_repos 订阅列表。"""
        if not isinstance(raw, list):
            return SourceReposConfig()
        repos: list[SourceRepoEntry] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            repos.append(
                SourceRepoEntry(
                    url=url,
                    enabled=cls._safe_bool(item.get("enabled"), True),
                    trust_state=cls._safe_str(item.get("trust_state"), "unverified"),
                    pinned_pubkey=cls._safe_str(item.get("pinned_pubkey"), ""),
                    refresh_ttl_seconds=cls._safe_int(
                        item.get("refresh_ttl_seconds"), 86400
                    ),
                    etag=cls._safe_str(item.get("etag"), ""),
                    added_at=cls._safe_str(item.get("added_at"), ""),
                    pinned_ref=cls._safe_str(item.get("pinned_ref"), ""),
                    last_snapshot_hash=cls._safe_str(
                        item.get("last_snapshot_hash"), ""
                    ),
                    ipfs_cid=cls._safe_str(item.get("ipfs_cid"), ""),
                )
            )
        return SourceReposConfig(repos=repos)

    def _ui_get(self, *keys: str, default: Any = "") -> Any:
        """安全读取嵌套 ui 字段，如 config._ui_get("reader_font_path")。"""
        val: Any = self.ui
        for key in keys:
            if not isinstance(val, dict):
                return default
            val = val.get(key, default)
        return val

    @staticmethod
    def _safe_int(value, default: int = 0) -> int:
        # ADR-660：非有限数（NaN/Infinity/1e999）回 default，
        # int(inf) 的 OverflowError 不再崩启动。
        return finite_int(value, default)

    @staticmethod
    def _safe_str(value, default: str = "", *, allow_empty: bool = True) -> str:
        if not isinstance(value, str):
            return default
        if not allow_empty and not value.strip():
            return default
        return value

    @staticmethod
    def _safe_bool(value, default: bool = False) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            v = value.strip().lower()
            if v in ("true", "1", "yes"):
                return True
            if v in ("false", "0", "no", ""):
                return False
            return default
        if isinstance(value, float) and not math.isfinite(value):
            # ADR-660：NaN != 0 恒真会把损坏值读成 True，非有限回 default。
            return default
        if isinstance(value, (int, float)):
            return value != 0
        return default

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        """JSON → float 安全转换。

        直接 int() 会截断浮点（如 30.5 → 30），本方法保留精度；
        非数字类型/非法字符串回退 default。
        """
        # ADR-660：NaN/Infinity/超大 int 回 default，不毒化 timeout 等字段。
        return finite_float(value, default)

    @property
    def default_text_source_key(self) -> str:
        return self.text_source_config.default_key

    def get_text_source(self, key: str | None = None) -> TextSourceEntry | None:
        k = key or self.default_text_source_key
        return self.text_source_config.get_source(k)

    def update_text_source(self, key: str, label: str, local_path: str) -> None:
        """添加或更新一个本地文本源并持久化到 config.json（v2：{label, local_path}）。"""
        from .text_source_config import TextSourceEntry

        self.text_source_config.sources[key] = TextSourceEntry(
            key=key,
            label=label,
            local_path=local_path,
        )
        if not self.text_source_config.default_key:
            self.text_source_config.default_key = key
        self._save_to_file()

    def update_registry_url(
        self,
        *,
        primary_url: str | None = None,
        mirror_url: str | None = None,
    ) -> None:
        """更新 Registry 主地址订阅并持久化（v2 纯订阅化，ADR-013 决策 5）。

        v2 起 `registry.primary_url`/`mirror_url` 字段已删除，本方法只维护
        `source_repos` 订阅：
        - 显式传入 primary_url（新地址）→ 去重落一条订阅，并移除旧主订阅
        - primary_url 为空串（设置页语义"留空则禁用"）→ 移除当前主订阅
        - 目标地址已存在订阅（含被禁用）→ 同值重应用，不复活/不删除
        - 仅传 mirror_url（mirror-only）→ v2 无 mirror 概念，仅持久化不触碰订阅
        """
        if primary_url is None:
            # mirror-only：无订阅动作，仅持久化（兼容旧调用方）
            self._save_to_file()
            return

        old_primary = ""
        for repo in self.source_repos.repos:
            if repo.enabled and not repo.url.startswith("file://"):
                old_primary = repo.url
                break

        new_primary = primary_url.strip().rstrip("/") if primary_url else ""

        # 同值重应用：目标地址已存在订阅（无论启用与否）→ 仅持久化，不触碰
        # 订阅，避免复活用户主动禁用/删除的订阅。
        if any(r.url == new_primary for r in self.source_repos.repos):
            self._save_to_file()
            return

        # 清空地址 → 移除当前主订阅（僵尸订阅清理）
        if not new_primary:
            if old_primary:
                self.remove_source_repo(old_primary)
            else:
                self._save_to_file()
            return

        # 换地址 → 移除旧主订阅，去重落新订阅（add_source_repo 内部去重并启用）
        if old_primary and old_primary != new_primary:
            self.remove_source_repo(old_primary)
        self.add_source_repo(new_primary)

    def update_scripts_enabled(self, enabled: bool) -> None:
        """更新 ott-script（L3）开关并持久化到 config.json（ott 段）。"""
        self.ott.scripts_enabled = bool(enabled)
        self._save_to_file()

    def add_blocked_content_hash(self, content_hash: str) -> None:
        """加入本地内容屏蔽清单（takedown 生效）并持久化。"""
        cleaned = content_hash.strip()
        if cleaned and cleaned not in self.blocked_content_hashes:
            self.blocked_content_hashes.append(cleaned)
            self._save_to_file()

    def remove_blocked_content_hash(self, content_hash: str) -> bool:
        """从本地内容屏蔽清单移除；存在才持久化并返回 True。"""
        cleaned = content_hash.strip()
        remaining = [h for h in self.blocked_content_hashes if h != cleaned]
        if len(remaining) == len(self.blocked_content_hashes):
            return False
        self.blocked_content_hashes = remaining
        self._save_to_file()
        return True

    def add_source_repo(
        self, url: str, *, added_at: str = "", ipfs_cid: str = ""
    ) -> SourceRepoEntry:
        """添加一条源仓库订阅并持久化。

        ADR-464：``ipfs_cid`` 为订阅时从注册表 hub 携带的目录 CID（发现页
        适配器从注册表缓存查得）；非法值由 ``SourceRepoEntry`` 校验落空串。
        去重路径：同 url 已存在时改为启用，且传入合法 CID 与已存不同时
        更新已存 CID（发现页重订阅即刷新 CID）。
        """
        url = url.strip().rstrip("/") if url else ""
        # 去重：同 url 不重复添加，改为启用
        for repo in self.source_repos.repos:
            if repo.url == url:
                repo.enabled = True
                if ipfs_cid and is_valid_ipfs_cid(ipfs_cid):
                    repo.ipfs_cid = ipfs_cid
                self._save_to_file()
                return repo
        from datetime import datetime, timezone

        entry = SourceRepoEntry(
            url=url,
            enabled=True,
            trust_state="unverified",
            added_at=added_at or datetime.now(timezone.utc).isoformat(),
            ipfs_cid=ipfs_cid,
        )
        self.source_repos.repos.append(entry)
        self._save_to_file()
        return entry

    def set_source_repo_ipfs_cid(self, url: str, cid: str) -> bool:
        """设置/清除一条订阅携带的注册表 IPFS CID 并持久化（ADR-464）。

        - ``cid`` 为空串 → 清除已存 CID；
        - ``cid`` 非法（见 ``ott_sdk.normalize.is_valid_ipfs_cid``）→ 拒绝，
          不写盘，返回 False；
        - 订阅不存在 → 拒绝，返回 False；
        - 与已存相同 → 不写盘，返回 True。
        调用方：注册表索引刷新后，订阅的 hub 声明了更新的 CID 时同步。
        """
        url = url.strip().rstrip("/") if url else ""
        cid = cid.strip() if isinstance(cid, str) else ""
        if cid and not is_valid_ipfs_cid(cid):
            return False
        for repo in self.source_repos.repos:
            if repo.url == url:
                if repo.ipfs_cid == cid:
                    return True
                repo.ipfs_cid = cid
                self._save_to_file()
                return True
        return False

    def remove_source_repo(self, url: str) -> bool:
        """移除一条源仓库订阅并持久化。"""
        url = url.strip().rstrip("/") if url else ""
        new_repos = [r for r in self.source_repos.repos if r.url != url]
        if len(new_repos) == len(self.source_repos.repos):
            return False
        self.source_repos.repos = new_repos
        self._save_to_file()
        return True

    def set_source_repo_enabled(self, url: str, enabled: bool) -> None:
        """启用/禁用一条源仓库订阅并持久化。"""
        url = url.strip().rstrip("/") if url else ""
        for repo in self.source_repos.repos:
            if repo.url == url:
                repo.enabled = enabled
                self._save_to_file()
                return

    def set_source_repo_pinned_ref(self, url: str, ref: str) -> bool:
        """设置/清除一条订阅的 tag 钉扎并持久化（D2，ADR-416）。

        - ref 为空串 → 清除钉扎（恢复跟随订阅 URL 自带的 ref）；
        - ref 非法（见 ott_sdk.pinning.is_valid_repo_ref）→ 拒绝，不写盘；
        - URL 不是 raw.githubusercontent.com 形态（钉扎不可改写其 ref
          段，见 ott_sdk.pinning.pinned_manifest_url）→ 拒绝，不写盘；
        - 订阅不存在 → 拒绝。
        成功返回 True。钉扎变更即换拉取地址：旧 etag 属于旧地址的
        响应，清除以防对新地址误发条件请求；钉扎后的快照链按钉扎
        地址独立计算（见 RepoManifestCache），不碰 last_snapshot_hash。
        """
        url = url.strip().rstrip("/") if url else ""
        ref = ref.strip() if isinstance(ref, str) else ""
        if ref and not is_valid_repo_ref(ref):
            return False
        for repo in self.source_repos.repos:
            if repo.url == url:
                if ref and pinned_manifest_url(url, ref) is None:
                    return False
                if repo.pinned_ref == ref:
                    return True
                repo.pinned_ref = ref
                repo.etag = ""
                self._save_to_file()
                return True
        return False

    def set_source_refresh_override(
        self, authority: str, mode: str, interval_seconds: int = 0
    ) -> None:
        """设置某 authority 的刷新间隔覆盖（用户 per-source 覆盖）。

        无效 mode / 空 authority 忽略；interval_seconds ≤ 0 时不写秒数字段。
        """
        if not isinstance(authority, str) or not authority.strip():
            return
        if mode not in ("static", "interval", "on_demand"):
            return
        entry: dict = {"mode": mode}
        if (
            mode == "interval"
            and isinstance(interval_seconds, int)
            and interval_seconds > 0
        ):
            entry["interval_seconds"] = interval_seconds
        self.source_refresh_overrides.overrides[authority] = entry
        self._save_to_file()

    def clear_source_refresh_override(self, authority: str) -> None:
        self.source_refresh_overrides.overrides.pop(authority, None)
        self._save_to_file()

    def get_source_refresh_override(self, authority: str) -> dict | None:
        ov = self.source_refresh_overrides.overrides.get(authority)
        return dict(ov) if isinstance(ov, dict) else None

    def set_source_repo_trust(
        self, url: str, trust_state: str, pinned_pubkey: str = ""
    ) -> None:
        """更新订阅的信任状态并持久化。"""
        url = url.strip().rstrip("/") if url else ""
        for repo in self.source_repos.repos:
            if repo.url == url:
                repo.trust_state = trust_state
                if pinned_pubkey:
                    repo.pinned_pubkey = pinned_pubkey
                self._save_to_file()
                return

    def confirm_source_repo_trust(self, url: str) -> None:
        """用户显式确认信任订阅（TOFU pending → verified）。

        转移决策委托 ott_sdk.trust（Phase 3b-part2）；本方法只剩
        持久化与日志薄壳。保留已固定的公钥；无固定公钥的订阅不
        改变状态（confirm 仅针对 pending 且有 pinned_pubkey 的
        条目生效）。
        """
        url = url.strip().rstrip("/") if url else ""
        for repo in self.source_repos.repos:
            if repo.url == url:
                decision = decide_user_confirm(
                    current_state=repo.trust_state,
                    pinned_pubkey=repo.pinned_pubkey,
                )
                if decision.changed:
                    repo.trust_state = decision.next_state
                    self._save_to_file()
                    log_info(f"[RuntimeConfig] 用户确认信任订阅: {url}")
                return

    def reject_source_repo_trust(self, url: str) -> None:
        """用户显式拒绝信任订阅（pending → unverified，清空固定公钥）。

        转移决策委托 ott_sdk.trust（Phase 3b-part2）；本方法只剩
        持久化与日志薄壳。不删除订阅：清空 pinned_pubkey 后，下次
        刷新会重新评估并再次进入 pending，等待用户重新决策。
        """
        url = url.strip().rstrip("/") if url else ""
        for repo in self.source_repos.repos:
            if repo.url == url:
                decision = decide_user_reject(
                    current_state=repo.trust_state,
                    pinned_pubkey=repo.pinned_pubkey,
                )
                if decision.changed:
                    repo.trust_state = decision.next_state
                    repo.pinned_pubkey = decision.next_pinned_pubkey
                    self._save_to_file()
                    log_info(f"[RuntimeConfig] 用户拒绝信任订阅: {url}")
                return

    def update_source_repo_refresh(
        self,
        url: str,
        *,
        etag: str = "",
        trust_state: str = "",
        last_snapshot_hash: str = "",
    ) -> None:
        """由缓存层更新订阅的 etag / 信任状态 / TUF-lite 快照参照。"""
        url = url.strip().rstrip("/") if url else ""
        for repo in self.source_repos.repos:
            if repo.url == url:
                if etag:
                    repo.etag = etag
                if trust_state:
                    repo.trust_state = trust_state
                if last_snapshot_hash:
                    repo.last_snapshot_hash = last_snapshot_hash
                self._save_to_file()
                return

    def _save_to_file(self) -> bool:
        """将当前配置持久化到 config.json。

        - 有 baseline（加载 / 上次保存快照）时三方合并：只写
          本实例改过的键，他方（另一进程 / RinUI 直写）期间
          的修改保留（ADR-678，ui 旧特例并入通用口径，
          _ui_dirty 仍强制以本实例 ui 为准）；无 baseline 时
          整份写入并合并未知字段（前向兼容）
        - 旁路锁文件持锁至 replace 落盘（ADR-678），临界区内
          读现有文件再合并
        - 原子写：staged 唯一临时文件 + commit replace，崩溃 /
          序列化异常不会损坏原 config.json
        """
        target_path = (
            Path(self._config_path) if self._config_path else user_config_path()
        )
        if self._future_schema_version is not None:
            # ADR-750：未来版配置只读——本会话改动不落盘，记待落盘
            # 使文件被换回本版 schema 时 flush 能补写；守卫每次
            # 重查，绝不降级覆盖。
            self._save_pending = True
            log_error(
                "[RuntimeConfig] 配置为未来 schema_version="
                f"{self._future_schema_version}，拒绝降级覆盖: {target_path}"
            )
            return False
        try:
            new_data = self._to_dict()
            target_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with _config_lock(target_path) as resolved:
                existing: dict = {}
                if resolved.exists() and resolved.stat().st_size > 0:
                    try:
                        with open_regular_file(resolved, encoding="utf-8") as f:
                            loaded = bounded_json_load(f)
                        if isinstance(loaded, dict):
                            existing = loaded
                        else:
                            quarantine_corrupt_file(resolved)  # ADR-673
                    except (
                        json.JSONDecodeError,
                        FileTooLargeError,
                        UnicodeDecodeError,
                    ):
                        # ADR-673：运行期被外部改坏的配置先隔离再覆盖
                        quarantine_corrupt_file(resolved)
                    except OSError:
                        existing = {}

                future = self._future_schema(existing)
                if future is not None:
                    # ADR-750：运行期磁盘配置被换成未来版（双机同步
                    # 另一台已升级）——同样拒绝覆盖并转只读。
                    self._future_schema_version = future
                    self._save_pending = True
                    log_error(
                        "[RuntimeConfig] 磁盘配置已是未来 schema_version="
                        f"{future}，拒绝降级覆盖: {target_path}"
                    )
                    return False

                if self._baseline_data is None:
                    merged = dict(new_data)
                    for k, v in existing.items():
                        if k not in merged:
                            merged[k] = v
                    if not self._ui_dirty and "ui" in existing:
                        merged["ui"] = existing["ui"]
                else:
                    merged = _merge_changed(existing, self._baseline_data, new_data)
                    assert isinstance(merged, dict)
                    if self._ui_dirty:
                        merged["ui"] = new_data["ui"]

                # ADR-713：落盘前 ui 段同口径清洗——磁盘上被
                # 手改毒化的未知键不再经合并原样写回驻留。
                if "ui" in merged:
                    merged["ui"] = clean_ui_section(merged["ui"])

                text = json.dumps(merged, ensure_ascii=False, indent=4) + "\n"
                staged = stage_bytes(resolved, text.encode("utf-8"), mode=0o600)
                commit_staged(staged, resolved, mode=0o600)
                self._config_path = str(target_path)
                self._baseline_data = copy.deepcopy(new_data)
                self._ui_dirty = False
                self._save_pending = False
                return True
        except Exception as e:
            # ADR-684：记待落盘，退出前 flush_pending 重试；此前
            # 只记日志，最后一次改动失败且无下次保存即随进程丢。
            self._save_pending = True
            log_error(f"[RuntimeConfig] 持久化配置失败：{e}")
            return False

    def flush_pending(self) -> bool:
        """重试失败的配置落盘（ADR-684）；无待落盘视为已落盘。"""
        if not self._save_pending:
            return True
        return self._save_to_file()

    def reload(self) -> None:
        path = Path(self._config_path) if self._config_path else None
        if path and path.exists():
            try:
                data = bounded_json_loads(read_text_limited(path, MAX_LOCAL_JSON_BYTES))
            except (json.JSONDecodeError, OSError):
                # 损坏（含深嵌套，ADR-661）时保留现值，不让刷新打崩调用方
                log_error(f"[RuntimeConfig] 配置文件损坏，保留当前配置: {path}")
                return
            # ADR-750：reload 到未来版配置同样转只读，保存拒绝。
            self._future_schema_version = self._future_schema(data)
            updated = self._from_dict(data)
            self.typing_history_max_records = updated.typing_history_max_records
            self.blocked_content_hashes = updated.blocked_content_hashes
            self.text_source_config = updated.text_source_config
            self.wenlai = updated.wenlai
            self.ott = updated.ott
            self.update = updated.update
            self.source_repos = updated.source_repos
            self.source_refresh_overrides = updated.source_refresh_overrides
            self.ai = updated.ai
            self.text_session = updated.text_session
            self.typing = updated.typing
            self.weak_practice = updated.weak_practice
            self.ui = updated.ui
            self._baseline_data = copy.deepcopy(self._to_dict())
            # ADR-684：reload 以磁盘为准，未落盘改动随之放弃，
            # 待落盘标志与 ui 脏标志一并清（否则 flush 会把
            # reload 后的状态当待重试再写一遍、ui 强制覆盖他方）。
            self._save_pending = False
            self._ui_dirty = False

    def update_ui_config(self, **kwargs: Any) -> None:
        """更新 UI 配置字段并持久化。

        用法: runtime_config.update_ui_config(reader_font_path="/path")
        """
        # ADR-712：写入侧同口径——reader_font_path 毒化值
        # （非 str/超长）清为空串，不落盘驻留；空串为合法清除。
        if "reader_font_path" in kwargs:
            kwargs["reader_font_path"] = clean_local_path(kwargs["reader_font_path"])
        # ADR-713：其余写入键同口径——毒化未知值不入内存/落盘。
        kwargs = {
            key: value
            for key, value in kwargs.items()
            if key == "reader_font_path" or clean_bounded_json_value(value) is not None
        }
        self.ui.update(kwargs)
        self.ui = clean_ui_section(self.ui) | (
            {"reader_font_path": kwargs["reader_font_path"]}
            if "reader_font_path" in kwargs
            else {}
        )
        self._ui_dirty = True
        self._save_to_file()

    def _to_dict(self) -> dict:
        return {
            "schema_version": self.SCHEMA_VERSION,
            "default_text_source_key": self.default_text_source_key,
            "typing_history_max_records": self.typing_history_max_records,
            "blocked_content_hashes": list(self.blocked_content_hashes),
            "text_sources": {
                key: {
                    "label": source.label,
                    **({"local_path": source.local_path} if source.local_path else {}),
                }
                for key, source in self.text_source_config.sources.items()
            },
            "ott": {
                "cache_ttl_seconds": self.ott.cache_ttl_seconds,
                "max_content_bytes": self.ott.max_content_bytes,
                "scripts_enabled": self.ott.scripts_enabled,
                "route_mirrors": list(self.ott.route_mirrors),
                "route_probe_ttl_seconds": self.ott.route_probe_ttl_seconds,
            },
            "update": {
                "enabled": self.update.enabled,
                "auto_check": self.update.auto_check,
                "check_interval_hours": self.update.check_interval_hours,
                "channel": self.update.channel,
                "mirrors": list(self.update.mirrors),
            },
            "source_repos": [
                {
                    "url": repo.url,
                    "enabled": repo.enabled,
                    "trust_state": repo.trust_state,
                    **(
                        {"pinned_pubkey": repo.pinned_pubkey}
                        if repo.pinned_pubkey
                        else {}
                    ),
                    "refresh_ttl_seconds": repo.refresh_ttl_seconds,
                    **({"etag": repo.etag} if repo.etag else {}),
                    **({"added_at": repo.added_at} if repo.added_at else {}),
                    **({"pinned_ref": repo.pinned_ref} if repo.pinned_ref else {}),
                    **(
                        {"last_snapshot_hash": repo.last_snapshot_hash}
                        if repo.last_snapshot_hash
                        else {}
                    ),
                    **({"ipfs_cid": repo.ipfs_cid} if repo.ipfs_cid else {}),
                }
                for repo in self.source_repos.repos
            ],
            "source_refresh_overrides": dict(self.source_refresh_overrides.overrides),
            "wenlai": {
                "base_url": self.wenlai.base_url,
                "length": self.wenlai.length,
                "difficulty_level": self.wenlai.difficulty_level,
                "category": self.wenlai.category,
                "segment_mode": self.wenlai.segment_mode,
                "strict_length": self.wenlai.strict_length,
                "username": self.wenlai.username,
                "display_name": self.wenlai.display_name,
                "user_id": self.wenlai.user_id,
            },
            "ai": {
                "provider": self.ai.provider,
                "base_url": self.ai.base_url,
                "model": self.ai.model,
                "api_format": self.ai.api_format,
                "timeout": self.ai.timeout,
                "max_chars": self.ai.max_chars,
            },
            "text_session": {
                "small_file_threshold": self.text_session.small_file_threshold,
                "full_shuffle_threshold": self.text_session.full_shuffle_threshold,
            },
            "typing": {
                "chord_mode_enabled": self.typing.chord_mode_enabled,
                "penalized_speed_enabled": self.typing.penalized_speed_enabled,
            },
            "score_text": {
                "enabled_optional_items": list(self.score_text.enabled_optional_items),
                "slow_chars_limit": self.score_text.slow_chars_limit,
            },
            "weak_practice": {
                "char_count": self.weak_practice.char_count,
                "repetitions_per_char": self.weak_practice.repetitions_per_char,
                "line_length": self.weak_practice.line_length,
                "seed": self.weak_practice.seed,
                "weighted_repetitions": self.weak_practice.weighted_repetitions,
            },
            "ui": self.ui,
        }

    def update_ai_config(
        self,
        *,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        api_format: str | None = None,
        timeout: float | None = None,
        max_chars: int | None = None,
    ) -> None:
        if provider is not None and provider in AiConfig.PROVIDER_DEFAULTS:
            self.ai.provider = provider
            self.ai._resolve_defaults()
        if base_url is not None:
            self.ai.base_url = base_url.rstrip("/")
        if model is not None:
            self.ai.model = model
        if api_format is not None and api_format in AiConfig.API_FORMATS:
            self.ai.api_format = api_format
        if timeout is not None:
            self.ai.timeout = max(timeout, 5.0)
        if max_chars is not None:
            self.ai.max_chars = max(max_chars, 50)
        self._save_to_file()

    def update_wenlai_config(
        self,
        *,
        base_url: str | None = None,
        length: int | None = None,
        difficulty_level: int | None = None,
        category: str | None = None,
        segment_mode: str | None = None,
        strict_length: bool | None = None,
    ) -> None:
        if base_url is not None:
            self.wenlai.base_url = base_url.rstrip("/")
        if length is not None:
            self.wenlai.length = max(length, 0)
        if difficulty_level is not None:
            self.wenlai.difficulty_level = max(difficulty_level, 0)
        if category is not None:
            self.wenlai.category = category
        if segment_mode is not None:
            self.wenlai.segment_mode = (
                segment_mode if segment_mode in {"manual", "auto"} else "manual"
            )
        if strict_length is not None:
            self.wenlai.strict_length = strict_length
        self._save_to_file()

    def update_wenlai_user(
        self, username: str, display_name: str, user_id: int
    ) -> None:
        self.wenlai.username = username
        self.wenlai.display_name = display_name
        self.wenlai.user_id = user_id
        self._save_to_file()

    def clear_wenlai_user(self) -> None:
        self.wenlai.username = ""
        self.wenlai.display_name = ""
        self.wenlai.user_id = 0
        self._save_to_file()

    def update_typing_history_max_records(self, max_records: int) -> None:
        """更新打字历史最大保留条数并持久化。"""
        self.typing_history_max_records = clamp_finite_int(
            max_records, 100, 100000, self.typing_history_max_records
        )
        self._save_to_file()

    def update_typing_config(
        self,
        *,
        chord_mode_enabled: bool | None = None,
        penalized_speed_enabled: bool | None = None,
    ) -> None:
        """更新打字统计配置并持久化到 config.json（typing 段，ADR-145/147）。"""
        if chord_mode_enabled is not None:
            self.typing.chord_mode_enabled = bool(chord_mode_enabled)
        if penalized_speed_enabled is not None:
            self.typing.penalized_speed_enabled = bool(penalized_speed_enabled)
        self._save_to_file()

    def update_score_text_config(
        self,
        *,
        enabled_optional_items: list[str] | None = None,
        slow_chars_limit: int | None = None,
    ) -> None:
        """更新成绩文本配置并持久化到 config.json（score_text 段，ADR-148）。"""
        next_config = ScoreTextConfig(
            enabled_optional_items=self.score_text.enabled_optional_items
            if enabled_optional_items is None
            else enabled_optional_items,
            slow_chars_limit=self.score_text.slow_chars_limit
            if slow_chars_limit is None
            else slow_chars_limit,
        )
        self.score_text = next_config
        self._save_to_file()

    def update_weak_practice_config(
        self,
        *,
        char_count: int | None = None,
        repetitions_per_char: int | None = None,
        line_length: int | None = None,
        seed: int | None = None,
        weighted_repetitions: bool | None = None,
    ) -> None:
        """更新薄弱字练习生成参数并持久化（Phase 5-part5，见 ADR-124；种子见 ADR-125）。

        未传字段保持现值；越界值由 WeakPracticeConfig 钳制到 QML
        面板范围；与现值相等时不写盘——QML 参数变更处理器在读回
        与初始绑定时也会触发写调用，无变化不写可避免启动时多余写盘。
        种子语义：None 表示不传（保持现值），-1 表示每次随机，
        >= 0 表示固定种子；负值经 WeakPracticeConfig 归一为 -1。
        加权语义与种子同款：None 保持现值，True / False 写回对应值。
        """
        current = self.weak_practice
        updated = WeakPracticeConfig(
            char_count=(
                self._safe_int(char_count, current.char_count)
                if char_count is not None
                else current.char_count
            ),
            repetitions_per_char=(
                self._safe_int(repetitions_per_char, current.repetitions_per_char)
                if repetitions_per_char is not None
                else current.repetitions_per_char
            ),
            line_length=(
                self._safe_int(line_length, current.line_length)
                if line_length is not None
                else current.line_length
            ),
            seed=(
                self._safe_int(seed, current.seed) if seed is not None else current.seed
            ),
            weighted_repetitions=(
                weighted_repetitions
                if weighted_repetitions is not None
                else current.weighted_repetitions
            ),
        )
        if updated == current:
            return
        self.weak_practice = updated
        self._save_to_file()
