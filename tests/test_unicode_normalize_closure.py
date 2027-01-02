"""ADR-657 收口：打字文本 Unicode NFC 规范化单点。

此前载文与上屏都不做规范化：NFD 载文（macOS 剪贴板/文件、
跨平台 OTT 贡献）+ NFC 上屏时视觉完全相同的字逐字判错、
总字数对不上、完成判定不可达；乱序把组合符与基字拆散；
字符统计键按码点表示分叉。本文件锁死 ``utils.text_normalize``
语义与全仓载文发射点盘点。
"""

import ast
import unicodedata
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.application.session_context import TypingSessionContext
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.text_load_coordinator import TextLoadCoordinator
from src.backend.utils.text_normalize import normalize_text

REPO_ROOT = Path(__file__).resolve().parents[1]
NFD_CAFE = unicodedata.normalize("NFD", "café")
NFD_HANGUL = unicodedata.normalize("NFD", "한글")


def test_normalize_nfd_to_nfc():
    assert normalize_text(NFD_CAFE) == "café"
    assert len(normalize_text(NFD_CAFE)) == 4
    assert normalize_text(NFD_HANGUL) == "한글"


def test_normalize_already_nfc_returns_same_object():
    text = "中文打字 café"
    assert normalize_text(text) is text
    assert normalize_text("") == ""


def test_normalize_does_not_fold_compatibility_chars():
    # 只做 NFC 不做 NFKC：全角标点/圈数字是打字目标本身，不折叠
    assert normalize_text("，。！？①②") == "，。！？①②"
    assert normalize_text("ＡＢＣ") == "ＡＢＣ"


def test_prepare_typing_text_strips_newlines_and_normalizes():
    assert TextLoadCoordinator._prepare_typing_text(NFD_CAFE + "\r\n") == "café"


def _make_adapter(doc: str) -> tuple[TypingAdapter, TypingService]:
    service = TypingService(
        char_stats_service=CharStatsService(repository=NoopCharStatsRepository())
    )
    adapter = TypingAdapter(
        typing_service=service,
        score_gateway=MagicMock(),
        session_context=TypingSessionContext(),
    )
    service.set_plain_doc(doc)
    service.set_total_chars(len(doc))
    service.start()
    return adapter, service


def test_nfd_input_against_nfc_doc_scores_correct_and_completes():
    adapter, service = _make_adapter("café")
    # 下 pane 上屏 NFD：UTF-16 增量 5（e + 组合符占 2），计分按 NFC 4 字
    adapter.handleCommittedText(NFD_CAFE, 5)
    assert service.state.score_data.wrong_char_count == 0
    assert service.state.score_data.char_count == 4


def test_nfc_input_against_prepared_nfd_doc_scores_correct():
    doc = TextLoadCoordinator._prepare_typing_text(NFD_CAFE)
    adapter, service = _make_adapter(doc)
    adapter.handleCommittedText("café", 4)
    assert service.state.score_data.wrong_char_count == 0
    assert service.state.score_data.char_count == 4


def test_slice_mode_normalizes_before_slicing():
    ctx = TypingSessionContext()
    total = ctx.setup_slice_mode(NFD_CAFE * 2, 4, 1, 6.0, 100, 95, 1, "retype")
    assert total == 2
    assert ctx.get_current_slice_text() == "café"


def test_current_slice_content_setter_normalizes_and_shuffle_keeps_grapheme():
    ctx = TypingSessionContext()
    ctx.current_slice_content = NFD_CAFE
    assert ctx.current_slice_content == "café"
    shuffled = ctx.get_shuffled_slice_text()
    # 乱序后组合符不得脱离基字：结果仍是 NFC 且字符多重集不变
    assert unicodedata.is_normalized("NFC", shuffled)
    assert sorted(shuffled) == sorted("café")


def test_char_stats_accumulate_key_normalized():
    stats = CharStatsService(repository=NoopCharStatsRepository())
    # U+212B ANGSTROM SIGN 单码点，NFC 折为 U+00C5 Å
    stats.accumulate("Å", 100.0, False)
    stats.accumulate("Å", 100.0, False)
    assert list(stats._cache) == ["Å"]
    assert stats._cache["Å"].char_count == 2


def test_all_text_loaded_emits_go_through_normalize():
    """盘点：src 内每处 textLoaded.emit 首参必须经载文单点。

    允许形态：prepare_typing_text(...) 或协调器
    _prepare_typing_text(...)（内部即单点）。ADR-693 起只做
    NFC 的 normalize_text 不再算过关——不可打字符（换行/tab/
    零宽空格等）必须一并剥离。新增发射点绕过即失败，防 NFD
    或不可打字符从新入口漏进 QML 文档。

    ADR-722 起协调器先把 prepared = _prepare_typing_text(...)
    算好再清状态/发射（校验在副作用之前），故首参为名字时
    追踪同函数内该名字的全部赋值：每处赋值都必须是单点
    调用且在发射之前，才算过关。
    """

    def _is_prepare_call(node: ast.expr | None) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name | ast.Attribute)
            and (
                getattr(node.func, "id", None) == "prepare_typing_text"
                or getattr(node.func, "attr", None) == "_prepare_typing_text"
            )
        )

    offenders: list[str] = []
    emit_count = 0
    for path in sorted((REPO_ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents: dict[int, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[id(child)] = parent
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr == "emit"
                and isinstance(func.value, ast.Attribute)
                and func.value.attr == "textLoaded"
            ):
                continue
            emit_count += 1
            first = node.args[0] if node.args else None
            ok = _is_prepare_call(first)
            if not ok and isinstance(first, ast.Name):
                # 追踪同函数内该名字的赋值（ADR-722 prepared 形态）
                scope: ast.AST | None = node
                while scope is not None and not isinstance(
                    scope, ast.FunctionDef | ast.AsyncFunctionDef
                ):
                    scope = parents.get(id(scope))

                def _own_nodes(root: ast.AST):
                    # 同函数节点（不进嵌套函数/lambda 作用域）
                    stack = list(ast.iter_child_nodes(root))
                    while stack:
                        cur = stack.pop()
                        yield cur
                        if not isinstance(
                            cur,
                            ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
                        ):
                            stack.extend(ast.iter_child_nodes(cur))

                assigns = []
                stores = []
                if scope is not None:
                    for sub in _own_nodes(scope):
                        if (
                            isinstance(sub, ast.Name)
                            and isinstance(sub.ctx, ast.Store)
                            and sub.id == first.id
                        ):
                            stores.append(sub)
                        if isinstance(sub, ast.Assign) and any(
                            isinstance(t, ast.Name) and t.id == first.id
                            for t in sub.targets
                        ):
                            assigns.append(sub)
                # 该名字的每处写入都必须是发射前的单点赋值
                # （AnnAssign/海象/for 目标等其他写入形态一律不过关）
                covered = {
                    id(t)
                    for a in assigns
                    for t in a.targets
                    if isinstance(t, ast.Name) and t.id == first.id
                }
                ok = (
                    bool(assigns)
                    and all(id(s) in covered for s in stores)
                    and all(
                        _is_prepare_call(a.value) and a.lineno < node.lineno
                        for a in assigns
                    )
                )
            if not ok:
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}")
    assert emit_count == 16
    assert offenders == []
