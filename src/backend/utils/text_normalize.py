"""打字文本 Unicode 规范化、搜索折叠、自然序与字素簇段界单点（ADR-657/659/662/689/691/692/693/694）。

同一视觉文本有多种码点表示：``é`` 可为单码点 U+00E9（NFC），
也可为 ``e`` + 组合重音符 U+0301（NFD）；韩文音节同理可拆成
字母码点序列。macOS 侧文本（剪贴板、文件名、部分编辑器导出）
与跨平台贡献的 OTT 文本常带 NFD，而输入法上屏几乎恒为 NFC。
此前载文与输入都不做规范化：NFD 载文 + NFC 输入时视觉完全
相同的字被逐字判错、总字数对不上、完成判定永远不可达；
乱序还会把组合符与基字拆散到不同位置。

收敛到本叶子模块，任何层可导入：

- ``normalize_text``：统一 NFC。已是 NFC 时走 ``is_normalized``
  快路原样返回（中文文本恒 NFC，零拷贝、零行为变化）。
- 只做 NFC，不做 NFKC：NFKC 会把全角标点、①、²、罗马数字等
  兼容字符折成 ASCII/普通形式，改变打字目标本身——用户要练
  的正是原文字符，折叠等于偷换题目。
- ``normalize_text`` 本身不剥离零宽字符/BOM（ZWJ 参与 emoji
  组合）；载文落地另走 ``prepare_typing_text``（ADR-693）：
  不可打的控制/格式字符在进打字目标前统一剥离，ZWJ/ZWNJ
  作为成簇内容保留。

NFC 之后仍有不可组合的序列（``q`` + U+0301 无预组合形）、
ZWJ emoji、国旗、肤色修饰符等：按码点切段/乱序仍会把它们
拆散（段首孤立组合符无法输入、乱序后 emoji 解体）。ADR-659
在本模块补字素簇口径（UAX #29 子集，见 ``_break_before``）：
切段边界吸附到簇界、乱序以簇为单位。两处有意简化：区域
指示符整串算一簇（不按对切分，段界判定只需局部上下文、
不依赖串首奇偶）；ZWJ 之后一律不断（GB11 的 emoji 前置
条件省略）。印度系连字（GB9c）未实现：virama 是组合符
留在前一簇，后随辅音另起一簇。
"""

from __future__ import annotations

import random
import re
import unicodedata
from array import array
from typing import Any

_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")

_ZWJ = "\u200d"
_ZWNJ = "\u200c"

# GB9b Prepend（UAX #29 Grapheme_Cluster_Break=Prepend 的常用子集）
_PREPEND = frozenset(
    chr(cp)
    for cp in (
        *range(0x0600, 0x0606),
        0x06DD,
        0x070F,
        0x0890,
        0x0891,
        0x08E2,
        0x0D4E,
        0x110BD,
        0x110CD,
        *range(0x111C2, 0x111C6),
        0x111C9,
        0x111CC,
        *range(0x116B0, 0x116B6),
    )
)


def _as_text(text: Any) -> str:
    """直达面文本守卫（ADR-723）：非 str 一律回空串不裸崩。

    bytes/list/dict/None 不解码不 str() 冒充文本；合法 str
    原样返回（同一对象，快路零拷贝不变）。
    """
    return text if isinstance(text, str) else ""


def replace_lone_surrogates(text: str) -> str:
    """孤立代理码点一律换 U+FFFD；无代理时原样返回同一对象。

    孤立代理（U+D800–U+DFFF）不是合法 Unicode 标量：UTF-8
    编码必抛 ``UnicodeEncodeError``，载文一旦带入，哈希、
    落盘、导出全在下游逐个崩，且无法用输入法打出（完成判定
    不可达）。来源：JSON ``\\ud800`` 转义（ADR-662 已在解析
    单点替换）、CESU-8 文件、剪贴板 / QML 字符串。成对代理
    在 Python str 里已是星平面单码点，不受影响。
    """
    text = _as_text(text)
    if _LONE_SURROGATE_RE.search(text):
        return _LONE_SURROGATE_RE.sub("\ufffd", text)
    return text


def normalize_text(text: str) -> str:
    """返回 ``text`` 的 NFC 形式；已规范化时原样返回同一对象。

    先换孤立代理（ADR-662，见 ``replace_lone_surrogates``），
    再做 NFC。
    """
    text = replace_lone_surrogates(text)
    if unicodedata.is_normalized("NFC", text):
        return text
    return unicodedata.normalize("NFC", text)


# ADR-693 不可打字符：Cc（控制符，含 \t\n\r 与 C1）、Zl/Zp
# （U+2028/U+2029 行/段分隔符）、Cf（格式符：零宽空格、BOM、
# 软连字符、双向控制、词连接符、标签符等），唯 ZWJ/ZWNJ 除外
# ——二者参与 emoji/波斯文成簇，是内容不是格式噪声。Cf 区间
# 按 Unicode 15.0 类别表列全，收口测试以当前 unicodedata
# 全表扫描锁死（新版 Unicode 新增 Cf 时测试会指出需补区间）。
_UNTYPEABLE_RE = re.compile(
    "[\x00-\x1f\x7f-\x9f\u2028\u2029"
    "\u00ad\u0600-\u0605\u061c\u06dd\u070f\u0890\u0891\u08e2"
    "\u180e\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064"
    "\u2066-\u206f\ufeff\ufff9-\ufffb"
    "\U000110bd\U000110cd\U00013430-\U0001343f"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a"
    "\U000e0001\U000e0020-\U000e007f]"
)


def prepare_typing_text(text: str) -> str:
    """载文落地单点（ADR-693）：剥不可打字符 + NFC。

    此前各载文面清洗口径互不一致：剪贴板剥 tab 与一小撮不可见
    字符（却连 ZWJ/ZWNJ 一起剥，emoji 家族被拆散、波斯文词内
    连接被改掉，发文格式正文还漏 tab）；协调器只剥 ``\r\n``；
    bridge/文本/晴发文 adapter 只做 NFC，连换行都留。结果是
    同一文本换个来源就多出打不出的字（tab 抢焦点、零宽空格/
    BOM/U+2028/控制符输入法上不了屏），总字数含不可见字、
    完成判定不可达。现统一：Cc/Zl/Zp/Cf（ZWJ/ZWNJ 除外）
    一律剥离，再 NFC。空格类（半角/全角/NBSP）是可见内容、
    变体选择符/肤色修饰符是成簇内容，均保留。无不可打字符
    且已 NFC 时原样返回同一对象（中文文本零拷贝）。
    """
    text = _as_text(text)
    if _UNTYPEABLE_RE.search(text):
        text = _UNTYPEABLE_RE.sub("", text)
    return normalize_text(text)


# ADR-694 空格等价类：Unicode Zs 全部 17 个（半角/全角/NBSP/
# 窄 NBSP/EM 空格/细空格等）。输入法空格键只产出 U+0020 或
# U+3000（全/半角模式），其余 Zs 码点根本打不出来；网页/排版
# 软件粘来的文本却常带 NBSP（法语标点前、千分位）、U+202F、
# U+2009 等。载文保留原样展示（宽度是排版内容，ADR-693），
# 计分按等价类判对。
_SPACE_CHARS = frozenset(
    " \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
    "\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
)


def typing_chars_match(typed: str, target: str) -> bool:
    """计分逐字比对单点（ADR-694）：相等，或同属空格等价类。

    此前两处比对都是精确 ``!=``：目标是 NBSP/全角空格、用户
    按空格键打出半角空格，视觉同为空格却判错、连对清零、
    字准被扣；目标半角、输入法全角模式打出 U+3000 同样判
    错。等价只放宽空格类：全/半角标点（，。 vs ,.）是打字
    目标本身、输入法打得出，不等价；字母大小写、全角字母
    同理不等价。收口测试以 ``unicodedata`` 全表扫描锁死
    Zs 集合（新版 Unicode 新增 Zs 时测试指出补表）。
    """
    if not isinstance(typed, str) or not isinstance(target, str):
        return False
    if not typed or not target:
        return False
    return typed == target or (typed in _SPACE_CHARS and target in _SPACE_CHARS)


def fold_space_char(char: str) -> str:
    """字符统计键的空格折叠（ADR-694）：Zs 一律记 U+0020。

    计分已把空格类判为同一字，统计键再按变体分叉会把同一
    空格的耗时/错误拆到 NBSP、全角空格等不可见行里，弱字
    列表出现看不见的字。非空格原样返回。
    """
    if not isinstance(char, str):
        return ""
    return " " if char in _SPACE_CHARS else char


_SEARCH_INVISIBLE_SPACE = re.compile("[\u200b\ufeff]")


def fold_for_search(text: str) -> str:
    """搜索折叠单点（ADR-691）：NFKC + casefold，只用于查找匹配。

    与 ``normalize_text`` 的口径刻意不同：打字目标只做 NFC，
    NFKC 折叠全角/兼容字符等于偷换题目；搜索则相反——用户用
    中文输入法打出的全角 ``ＴＡＮＧ``、从网页粘来的零宽空格、
    macOS 侧 NFD 标题，都应与半角/NFC 形态互相命中。casefold
    而非 lower：``ß`` 与 ``ss``、词尾 ``ς`` 与 ``σ`` 同查。
    零宽空格/BOM 视作词界空格（粘贴文本常见，两侧同口径）。
    QML 侧同口径单点为 ``helpers/SearchText.js``，改一处须
    同步另一处（收口测试以样本表锁死双实现一致）。
    """
    folded = unicodedata.normalize("NFKC", replace_lone_surrogates(text))
    return _SEARCH_INVISIBLE_SPACE.sub(" ", folded).casefold()


def search_tokens(query: str) -> list[str]:
    """查询切词：折叠后按任意空白（半角/全角/NBSP 等）切分。

    多词为 AND 语义（见 ``matches_search``）：``李白 唐诗``
    与 ``唐诗 李白`` 同查，词可落在标题/源名/标签等不同字段。
    """
    return fold_for_search(query).split()


def matches_search(haystack: str, query: str) -> bool:
    """每词都是折叠后 haystack 的子串才命中；空查询恒命中。"""
    if not isinstance(haystack, str) or not isinstance(query, str):
        return False
    tokens = search_tokens(query)
    if not tokens:
        return True
    folded = fold_for_search(haystack)
    return all(token in folded for token in tokens)


_DIGIT_RUN_RE = re.compile(r"([0-9]+)")


def natural_sort_key(text: str) -> tuple:
    """自然序单点（ADR-692）：名称列表按人读数字的顺序排。

    旧口径只有练单器一处自然序（且只 ``lower``），本地文章/
    字体/字提示/发现页名称全是码点序：第 10 章排在第 2 章前、
    ``B1`` 排在 ``a2`` 前（大写码点小）、全角 ``第２章`` 沉到
    半角之后。先走搜索折叠（NFKC + casefold，全角数字/字母、
    ① 等兼容形与半角同值），再把 ASCII 数字串按数值比——
    用（去前导零后的长度, 数字串）而非 ``int()``，任意长数字
    串（远程名称可达数千位）不撞 int 转换上限、JS 侧同口径
    不丢精度。折叠后相等（``01``/``1``、``A``/``a``、全角/
    半角）以原文码点序收尾，保证全序确定、与输入顺序无关。
    QML 侧同口径单点为 ``helpers/NaturalSort.js``，改一处须
    同步另一处（收口测试以样本表锁死双实现一致）。
    """
    parts: list[tuple] = []
    for part in _DIGIT_RUN_RE.split(fold_for_search(text)):
        if not part:
            continue
        if part.isascii() and part.isdigit():
            stripped = part.lstrip("0")
            parts.append((0, len(stripped), stripped))
        else:
            parts.append((1, part))
    return (tuple(parts), _as_text(text))


def _is_extend(ch: str) -> bool:
    """GB9 Extend：组合符、变体选择符、键帽、标签、肤色修饰符。"""
    cp = ord(ch)
    if 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F:
        return True
    if unicodedata.combining(ch):
        return True
    return unicodedata.category(ch) in ("Mn", "Me")


def _is_regional_indicator(ch: str) -> bool:
    return 0x1F1E6 <= ord(ch) <= 0x1F1FF


def _hangul_class(ch: str) -> str | None:
    """GB6–GB8 的韩文字母/音节类：L / V / T / LV / LVT。"""
    cp = ord(ch)
    if 0x1100 <= cp <= 0x115F or 0xA960 <= cp <= 0xA97C:
        return "L"
    if 0x1160 <= cp <= 0x11A7 or 0xD7B0 <= cp <= 0xD7C6:
        return "V"
    if 0x11A8 <= cp <= 0x11FF or 0xD7CB <= cp <= 0xD7FB:
        return "T"
    if 0xAC00 <= cp <= 0xD7A3:
        return "LV" if (cp - 0xAC00) % 28 == 0 else "LVT"
    return None


def _is_control(ch: str) -> bool:
    # GB4/GB5：控制符前后断开（ZWJ/ZWNJ/标签已在调用方先行处理）
    return unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Zl", "Zp")


def _break_before(text: str, i: int) -> bool:
    """``text[i - 1]`` 与 ``text[i]`` 之间是否允许断开（簇界）。

    只看相邻两字符（区域指示符整串一簇的简化使判定局部化），
    故段界吸附只需边界附近的窗口文本，结果与全文判定一致。
    """
    prev, ch = text[i - 1], text[i]
    if prev == "\r" and ch == "\n":
        return False
    if ch in (_ZWJ, _ZWNJ) or _is_extend(ch):
        return False  # GB9
    if unicodedata.category(ch) == "Mc":
        return False  # GB9a SpacingMark
    if prev == _ZWJ:
        return False  # GB11 简化：ZWJ 后不断
    if prev in _PREPEND:
        return False  # GB9b
    if _is_control(prev) or _is_control(ch):
        return True  # GB4/GB5
    if _is_regional_indicator(prev) and _is_regional_indicator(ch):
        return False  # 简化：区域指示符整串一簇（UAX #29 按对切）
    prev_h, ch_h = _hangul_class(prev), _hangul_class(ch)
    if prev_h is not None and ch_h is not None:
        if prev_h == "L" and ch_h in ("L", "V", "LV", "LVT"):
            return False  # GB6
        if prev_h in ("LV", "V") and ch_h in ("V", "T"):
            return False  # GB7
        if prev_h in ("LVT", "T") and ch_h == "T":
            return False  # GB8
    return True


def grapheme_clusters(text: str) -> list[str]:
    """按字素簇切分；拼接结果恒等于原文。非 str 回空表（ADR-723）。"""
    text = _as_text(text)
    if not text:
        return []
    if not has_cluster_forming(text):
        return list(text)
    clusters: list[str] = []
    start = 0
    for i in range(1, len(text)):
        if _break_before(text, i):
            clusters.append(text[start:i])
            start = i
    clusters.append(text[start:])
    return clusters


def shuffle_text_clusters(text: str, rng: random.Random | None = None) -> str:
    """全文乱序单点（ADR-689）：NFC 后以字素簇为单位 shuffle。

    所有乱序面（全文/分片/当前文本/自定义文本）共用本函数，
    不再各写 ``list(text)`` 码点乱序或 QML ``split('')``
    UTF-16 码元乱序——后者连星平面字的代理对都拆散，产出
    孤立代理、无法输入。无成簇字符时簇列表即码点列表，
    同 seed 排列与旧口径逐字一致（分片进度 seed 复现不变）；
    含簇文本旧排列本就拆簇，seed 复现改按簇口径。
    ``rng`` 为 None 时用全局随机源。
    """
    clusters = grapheme_clusters(normalize_text(text))
    # ADR-723：rng 只认 random.Random，毒化 rng 回全局随机源不裸崩。
    (rng if isinstance(rng, random.Random) else random).shuffle(clusters)
    return "".join(clusters)


def cluster_offsets(text: str) -> array:
    """每簇起始码点偏移（含末尾哨兵 ``len(text)``），供大文本乱序。

    ``array('i')`` 每簇 4 字节，避免簇字符串列表的内存膨胀；
    文本长度须 < 2**31（调用方以物化上限保证）。
    """
    text = _as_text(text)
    if not text:
        return array("i", [0])
    if not has_cluster_forming(text):
        return array("i", range(len(text) + 1))
    offsets = array("i", [0])
    for i in range(1, len(text)):
        if _break_before(text, i):
            offsets.append(i)
    offsets.append(len(text))
    return offsets


def has_cluster_forming(text: str) -> bool:
    """文本是否含会与相邻字符成簇的字符（逐字判定，与切分位置无关）。

    全文无此类字符时每码点自成一簇，按码点置换/切分即簇安全。
    """
    for ch in _as_text(text):
        cp = ord(ch)
        # 快路：ASCII/Latin-1（除 \r）、CJK、假名（除组合浊点
        # U+3099/U+309A）、韩文音节恒不成簇（音节需字母伙伴，
        # 字母本身会被检出），中文文本扫描近乎零成本。
        if cp < 0x300:
            if ch == "\r":
                return True
            continue
        if (
            0x3400 <= cp <= 0x9FFF
            or 0xF900 <= cp <= 0xFAFF
            or 0xAC00 <= cp <= 0xD7A3
            or (0x3040 <= cp <= 0x30FF and cp not in (0x3099, 0x309A))
        ):
            continue
        if (
            ch in (_ZWJ, _ZWNJ)
            or ch in _PREPEND
            or ch == "\r"
            or _is_extend(ch)
            or _is_regional_indicator(ch)
            or unicodedata.category(ch) == "Mc"
            or _hangul_class(ch) in ("L", "V", "T")
        ):
            return True
    return False


def snap_boundary(text: str, pos: int, max_advance: int) -> int:
    """把切分点 ``pos`` 向后吸附到最近的簇界（至多前进 ``max_advance``）。

    簇长超过吸附上限时返回原 ``pos``（旧口径硬切）：调用方以
    ``slice_size - 1`` 为上限，保证吸附后的段恒非空且各段
    恰好拼回全文（段 k 终点与段 k+1 起点是同一吸附函数）。
    ADR-723：text 非 str 回 0；pos/max_advance 只认真 int /
    整数值 float，毒化（NaN/字符串/bool/非整数）pos 回 0、
    max_advance 回 0，不裸崩不回 NaN 位置。
    """
    text = _as_text(text)
    clean_pos = _clean_index(pos)
    if clean_pos is None or clean_pos <= 0:
        return 0
    if clean_pos >= len(text):
        return len(text)
    clean_advance = _clean_index(max_advance)
    advance = clean_advance if clean_advance is not None and clean_advance > 0 else 0
    i = clean_pos
    while i < len(text) and i - clean_pos < advance and not _break_before(text, i):
        i += 1
    if i < len(text) and not _break_before(text, i):
        return clean_pos
    return i


def _clean_index(value: Any) -> int | None:
    """下标清洗：真 int / 整数值 float → int，其余 None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if (
        isinstance(value, float)
        and value == value
        and abs(value) != float("inf")
        and value.is_integer()
    ):
        return int(value)
    return None
