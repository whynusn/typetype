"""ADR-694 收口：空格等价类归单点 typing_chars_match。

旧口径计分两处精确 ``!=``（探针实测）：目标 NBSP/全角空格/
EM 空格/窄 NBSP、用户按空格键打出半角空格，视觉同为空格却
判错；目标半角、输入法全角模式打出 U+3000 同样判错。输入法
空格键只产出 U+0020/U+3000，其余 Zs 码点打不出来，含它们的
目标恒错一字、连对清零。本文件锁死等价类语义（Zs 全表扫描
防漏列、非空格不等价）与计分追加/替换两路、字符统计键折叠
同口径。
"""

import unicodedata
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.utils.text_normalize import fold_space_char, typing_chars_match

ALL_ZS = [chr(cp) for cp in range(0x110000) if unicodedata.category(chr(cp)) == "Zs"]


def _service(target: str) -> TypingService:
    svc = TypingService()
    svc.set_total_chars(len(target))
    svc.set_plain_doc(target)
    svc._state.is_started = True
    return svc


def test_all_zs_mutually_match_full_table():
    # 以当前 unicodedata 全表为准：Zs 表漏列（新版 Unicode
    # 新增 Zs）时此测试失败，指出需补表，而不是静默判错。
    assert len(ALL_ZS) == 17
    for typed in ALL_ZS:
        for target in ALL_ZS:
            assert typing_chars_match(typed, target), (
                hex(ord(typed)),
                hex(ord(target)),
            )
        assert fold_space_char(typed) == " "


def test_non_space_not_equivalent():
    # 全/半角标点与字母是打字目标本身、输入法打得出，不等价
    assert not typing_chars_match(",", "，")
    assert not typing_chars_match(".", "。")
    assert not typing_chars_match("a", "Ａ")
    assert not typing_chars_match("A", "a")
    # 空格与非空格、零宽空格（Cf，载文已剥）不混入等价类
    assert not typing_chars_match(" ", "甲")
    assert not typing_chars_match("\u200b", " ")
    assert fold_space_char("甲") == "甲"
    assert typing_chars_match("甲", "甲")


def test_scoring_append_path_space_variants_correct():
    for target_space in ("\u00a0", "\u3000", "\u2003", "\u202f", "\u2009"):
        svc = _service(f"甲{target_space}乙")
        updates, completed = svc.handle_committed_text("甲 乙", 3)
        assert svc.score_data.wrong_char_count == 0, hex(ord(target_space))
        assert [is_error for _, _, is_error in updates] == [False, False, False]
        assert completed
    # 反向：目标半角、输入法全角模式打出 U+3000
    svc = _service("甲 乙")
    svc.handle_committed_text("甲\u3000乙", 3)
    assert svc.score_data.wrong_char_count == 0
    # 真错字仍判错、连对仍清零
    svc = _service("甲\u00a0乙")
    svc.handle_committed_text("甲x乙", 3)
    assert svc.score_data.wrong_char_count == 1


def test_scoring_replace_path_space_variants_correct():
    # 删除/替换分支（grow_length <= 0）与追加分支同口径
    svc = _service("甲\u00a0乙")
    svc.handle_committed_text("甲x乙", 3)
    assert svc.score_data.wrong_char_count == 1
    # 等长替换中间字：删一位再补空格（下 pane 实际形态）
    svc.handle_committed_text("", -1)
    updates, _ = svc.handle_committed_text(" ", 0)
    assert svc.score_data.wrong_char_count == 0
    assert updates[0][2] is False


def test_char_stats_key_folds_space_variants(tmp_path: Path):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "stats.db"))
    svc = CharStatsService(repository=repo)
    svc.accumulate("\u00a0", 100.0, False)
    svc.accumulate("\u3000", 200.0, False)
    svc.accumulate(" ", 300.0, True)
    svc.accumulate("甲", 100.0, False)
    cache = svc.get_all()
    assert set(cache) == {" ", "甲"}
    assert cache[" "].char_count == 3
    assert cache[" "].error_char_count == 1


def test_slow_entries_match_folded_space_key(tmp_path: Path):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "stats.db"))
    svc = CharStatsService(repository=repo)
    svc.accumulate("\u00a0", 900.0, False)
    entries = svc.get_slow_entries("甲\u00a0乙")
    assert entries == [("\u00a0", 0.9)]
