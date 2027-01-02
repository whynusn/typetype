"""ADR-687：已提交文本真相收口。

探针背景（按 QML 真实形态调用）：删除恒以 ("", -N) 发出，
旧实现错字数不回算（删错字后字准可为负）；粘贴超打越过
全文长度的字数全额计入成绩/history/totals；已打星平面字
一次退格按原文 BMP 字宽换算、连带多删；等长替换
growLength=0 被 QML 门控吞掉、改对末字也不完成。
"""

from pathlib import Path
from unittest.mock import MagicMock

from src.backend.domain.services.typing_service import TypingService
from src.backend.domain.typing_events import replay, states_equal
from src.backend.presentation.adapters.typing_adapter import TypingAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]


def _svc(text: str) -> TypingService:
    s = TypingService()
    s.set_total_chars(len(text))
    s.set_plain_doc(text)
    s.clear()
    s.start()
    return s


def test_delete_wrong_chars_recomputes_wrong_count():
    s = _svc("测试文本内容")
    s.handle_committed_text("测错错", 3)
    assert (s.score_data.char_count, s.score_data.wrong_char_count) == (3, 2)
    s.handle_committed_text("", -2)  # QML 删除形态：空串 + 负增量
    assert (s.score_data.char_count, s.score_data.wrong_char_count) == (1, 0)
    s.handle_committed_text("", -1)
    assert (s.score_data.char_count, s.score_data.wrong_char_count) == (0, 0)


def test_overflow_paste_clamped_to_total():
    s = _svc("测试文本")
    _, completed = s.handle_committed_text("测试文本" + "填" * 40, 44)
    assert completed
    assert s.score_data.char_count == 4
    assert s.score_data.wrong_char_count == 0
    assert s.get_history_record()["charNum"] == 4


def test_delete_overflow_does_not_unscore():
    s = _svc("测试文本")
    s.handle_committed_text("测试文本" + "填" * 10, 14)
    assert s.score_data.char_count == 4
    s.handle_committed_text("", -10)  # 删掉的只是超额部分
    assert s.score_data.char_count == 4
    s.handle_committed_text("", -1)  # 再删才动计分区间
    assert s.score_data.char_count == 3


def test_equal_length_replace_recomputes_and_completes():
    s = _svc("测试文本")
    _, completed = s.handle_committed_text("测错错错", 4)
    assert not completed
    assert s.score_data.wrong_char_count == 3
    # 等长替换尾段（grow=0）：改对后错字回算且完成判定触发
    _, completed = s.handle_committed_text("试文本", 0)
    assert completed
    assert s.score_data.wrong_char_count == 0
    assert s.score_data.char_count == 4


def test_replace_last_char_only_completes():
    s = _svc("测试文本")
    s.handle_committed_text("测试文错", 4)
    _, completed = s.handle_committed_text("本", 0)
    assert completed
    assert s.score_data.wrong_char_count == 0


def test_astral_backspace_deletes_one_codepoint():
    # 已打「测😀」：UTF-16 增量 3；一次退格删 emoji 发 ("", -2)，
    # 换算须按已打镜像字宽，只删 emoji 不连带「测」。
    service = _svc("测试文本")
    adapter = TypingAdapter(
        typing_service=service,
        score_gateway=MagicMock(),
        session_context=MagicMock(),
    )
    adapter.handleCommittedText("测\U0001f600", 3)
    assert service.score_data.char_count == 2
    assert service.score_data.wrong_char_count == 1
    adapter.handleCommittedText("", -2)
    assert service.score_data.char_count == 1
    assert service.score_data.wrong_char_count == 0


def test_replay_equivalence_with_edits():
    s = _svc("测试文本内容")
    s.handle_committed_text("测错错", 3)
    s.handle_committed_text("", -2)
    s.handle_committed_text("试文本内容填填", 7)
    s.handle_committed_text("", -2)
    assert states_equal(s.state, replay(s._events))


def test_qml_equal_replace_not_gated_out():
    qml = (REPO_ROOT / "src/qml/typing/LowerPane.qml").read_text(encoding="utf-8")
    assert "isEqualReplace" in qml
    assert "if (growLength || isEqualReplace)" in qml
