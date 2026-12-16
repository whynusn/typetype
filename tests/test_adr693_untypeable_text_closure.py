"""ADR-693 收口：载文不可打字符归单点 prepare_typing_text。

旧口径各载文面清洗互不一致（探针实测）：剪贴板剥 tab 与一小撮
不可见字符，却连 ZWJ/ZWNJ 一起剥（emoji 家族被拆散、波斯文
词内连接被改掉），发文格式正文还漏 tab；协调器只剥 \\r\\n；
bridge/文本/晴发文 adapter 只做 NFC，连换行都留。同一文本换
个来源就多出打不出的字（tab 抢焦点、零宽空格/BOM/U+2028/
控制符输入法上不了屏），总字数含不可见字、完成判定不可达。
本文件锁死单点语义（Cc/Zl/Zp/Cf 剥离、ZWJ/ZWNJ 与可见内容
保留、全表扫描防 Cf 区间漏列）与各接线面同口径。
"""

import unicodedata

from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.presentation.text_load_coordinator import TextLoadCoordinator
from src.backend.utils.text_normalize import prepare_typing_text

FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
PERSIAN_ZWNJ = "می\u200cخواهم"


def test_strips_controls_and_separators():
    assert prepare_typing_text("甲\t乙\n丙\r丁\x0b戊\x0c己") == "甲乙丙丁戊己"
    assert prepare_typing_text("甲\u2028乙\u2029丙\x85丁") == "甲乙丙丁"
    assert prepare_typing_text("甲\x00乙\x01丙\x1f丁\x7f戊\x9f己") == "甲乙丙丁戊己"


def test_strips_invisible_format_chars():
    assert prepare_typing_text("甲\u200b乙\ufeff丙\u00ad丁\u2060戊") == "甲乙丙丁戊"
    assert prepare_typing_text("甲\u200e乙\u200f丙\u202a丁\u202e戊") == "甲乙丙丁戊"
    assert prepare_typing_text("甲\U000e0041乙\U000e0001丙") == "甲乙丙"


def test_all_cf_except_zwj_zwnj_stripped_full_table():
    # 以当前 unicodedata 全表为准：Cf 区间表漏列（新版 Unicode
    # 新增 Cf）时此测试失败，指出需补区间，而不是静默漏剥。
    all_cf = "".join(
        chr(cp) for cp in range(0x110000) if unicodedata.category(chr(cp)) == "Cf"
    )
    assert prepare_typing_text(all_cf) == "\u200c\u200d"
    all_cc = "".join(
        chr(cp) for cp in range(0x110000) if unicodedata.category(chr(cp)) == "Cc"
    )
    assert prepare_typing_text(all_cc) == ""


def test_keeps_zwj_zwnj_and_visible_content():
    assert prepare_typing_text(FAMILY) == FAMILY
    assert prepare_typing_text(PERSIAN_ZWNJ) == PERSIAN_ZWNJ
    # 空格类是可见内容（半角/全角/NBSP）、变体选择符与肤色
    # 修饰符是成簇内容、全角标点是打字目标本身，均不剥不折
    assert prepare_typing_text("甲 乙\u3000丙\u00a0丁") == "甲 乙\u3000丙\u00a0丁"
    assert (
        prepare_typing_text("❤️\U0001f44d\U0001f3fd，。①")
        == "❤️\U0001f44d\U0001f3fd，。①"
    )


def test_nfc_and_fast_path_identity():
    nfd = unicodedata.normalize("NFD", "café")
    assert prepare_typing_text(nfd + "\u200b") == "café"
    text = "中文打字 café"
    assert prepare_typing_text(text) is text
    assert prepare_typing_text("") == ""


def test_clipboard_same_caliber_and_keeps_zwj():
    extract = LoadTextUseCase._extract_clipboard_text
    assert extract("甲\t乙\u200b丙\u2028丁")[0] == "甲乙丙丁"
    assert extract(FAMILY)[0] == FAMILY
    assert extract(PERSIAN_ZWNJ)[0] == PERSIAN_ZWNJ
    # 发文格式正文此前漏 tab，现与普通剪贴板同口径
    sender = "标题\n甲\t乙\u200b丙\n-----第1段-TypeType"
    assert extract(sender) == ("甲乙丙", "1")


def test_coordinator_delegates_to_single_point():
    prepare = TextLoadCoordinator._prepare_typing_text
    assert prepare("甲\t乙\u200b丙\r\n丁") == "甲乙丙丁"
    assert prepare(FAMILY) == FAMILY


def test_slice_mode_counts_exclude_untypeable():
    ctx = TypingSessionContext()
    # 剥后 4 字、片长 2 → 2 片（旧口径不可见字占片长与总字数）
    total = ctx.setup_slice_mode(
        "甲\u200b乙\t丙\u2028丁", 2, 1, 6.0, 100, 95, 1, "retype"
    )
    assert total == 2
    assert ctx.get_current_slice_text() == "甲乙"
    ctx.current_slice_content = "甲\ufeff乙"
    assert ctx.current_slice_content == "甲乙"
