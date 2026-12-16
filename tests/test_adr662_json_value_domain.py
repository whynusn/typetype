"""ADR-662 JSON 值域收口测试。

ADR-661 收了嵌套深度，值域还有两类外部 JSON 毒值：
超 4300 位整数使 ``int()`` 抛裸 ``ValueError``（非
``JSONDecodeError``，配置含之启动即崩）；孤立代理
（``\\ud800`` 转义 / CESU-8 字节）UTF-8 编码必抛
``UnicodeEncodeError``，下游哈希 / 落盘 / 导出逐个崩。
本文件锁死单点口径（``utils.safe_json`` +
``ott_sdk.json_guard`` 同口径内联）、打字文本
``normalize_text`` 同口径与各迁移面。
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest

from src.backend.ott_sdk import json_guard
from src.backend.utils.safe_json import bounded_json_load, bounded_json_loads
from src.backend.utils.text_normalize import normalize_text, replace_lone_surrogates

HUGE_INT = "1" * 10_000
LONE = chr(0xD800)


class TestHugeInt:
    def test_huge_int_raises_json_decode_error(self) -> None:
        for text in (
            HUGE_INT,
            "-" + HUGE_INT,
            '{"a": ' + HUGE_INT + "}",
            "[" + HUGE_INT + "]",
        ):
            with pytest.raises(json.JSONDecodeError):
                bounded_json_loads(text)
            with pytest.raises(json.JSONDecodeError):
                json_guard.bounded_json_loads(text)
        with pytest.raises(json.JSONDecodeError):
            bounded_json_load(io.StringIO(HUGE_INT))

    def test_digit_limit_boundary_preserved(self) -> None:
        assert len(str(bounded_json_loads("1" * 4300))) == 4300
        with pytest.raises(json.JSONDecodeError):
            bounded_json_loads("1" * 4301)

    def test_custom_parse_int_not_overridden(self) -> None:
        assert bounded_json_loads('{"a": 1}', parse_int=lambda s: int(s) + 1) == {
            "a": 2
        }
        # 调用方自带 parse_int 时其语义自负（含超长整数）。
        assert bounded_json_loads(HUGE_INT, parse_int=len) == 10_000


class TestLoneSurrogates:
    def test_value_key_nested_replaced(self) -> None:
        result = bounded_json_loads(
            r'{"x": "a\ud800b", "\udc00": ["\udfff", {"y": "\ud83d"}]}'
        )
        assert result == {"x": "a�b", "�": ["�", {"y": "�"}]}
        # 替换后可编码、可哈希、可写回。
        hashlib.sha256(
            json.dumps(result, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

    def test_top_level_string_and_array(self) -> None:
        assert bounded_json_loads(r'"\ud800"') == "�"
        assert bounded_json_loads(r'["\ud800"]') == ["�"]

    def test_valid_pair_and_literal_escape_untouched(self) -> None:
        # 成对转义合并为星平面字符；字面 \ud800 文本原样保留。
        assert bounded_json_loads(r'"\ud83d\ude00"') == "\U0001f600"
        assert bounded_json_loads(r'"\\ud800"') == chr(92) + "ud800"
        assert bounded_json_loads(r'{"a": "[[["}') == {"a": "[[["}

    def test_cesu8_bytes_replaced(self) -> None:
        assert bounded_json_loads(b'"\xed\xa0\x80"') == "�"
        assert json_guard.bounded_json_loads(b'"\xed\xa0\x80"') == "�"

    def test_invalid_bytes_raise_json_decode_error(self) -> None:
        for raw in (b'"\xff"', b'{"a": "\xc3("}'):
            with pytest.raises(json.JSONDecodeError):
                bounded_json_loads(raw)
            with pytest.raises(json.JSONDecodeError):
                json_guard.bounded_json_loads(raw)

    def test_sdk_guard_parity(self) -> None:
        for text in (r'{"x": "\ud800"}', r'"\ud83d\ude00"', r'"\\ud800"', '{"a": 1}'):
            assert json_guard.bounded_json_loads(text) == bounded_json_loads(text)


class TestNormalizeText:
    def test_lone_surrogate_replaced_then_nfc(self) -> None:
        assert normalize_text("a" + LONE + "é") == "a�é"
        assert replace_lone_surrogates("中文") == "中文"
        assert normalize_text("\U0001f600") == "\U0001f600"


class TestMigratedSurfaces:
    def test_config_huge_int_falls_back_to_default(self, tmp_path: Path) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        path = tmp_path / "config.json"
        path.write_text(
            '{"typing_history_max_records": ' + HUGE_INT + "}", encoding="utf-8"
        )
        config = RuntimeConfig.load_from_file(str(path))
        assert isinstance(config, RuntimeConfig)

    def test_config_surrogate_persists_as_replacement(self, tmp_path: Path) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        path = tmp_path / "config.json"
        path.write_text(r'{"custom_score_text": "\ud800"}', encoding="utf-8")
        RuntimeConfig.load_from_file(str(path))
        # 此前迁移写回因 UnicodeEncodeError 失败、配置永不落盘。
        written = path.read_text(encoding="utf-8")
        assert LONE not in written
        assert "�" in written

    def test_history_store_huge_int_empty(self, tmp_path: Path) -> None:
        from src.backend.integration.json_typing_history_store import (
            JsonTypingHistoryStore,
        )

        path = tmp_path / "history.json"
        path.write_text("[" + HUGE_INT + "]", encoding="utf-8")
        assert JsonTypingHistoryStore(path).load() == {"version": 1, "records": []}

    def test_script_output_and_dsl_surrogate(self) -> None:
        from src.backend.ott_sdk.dsl_encode import json_decode
        from src.backend.ott_sdk.script_output import parse_script_stdout

        status, entries = parse_script_stdout(
            r'[{"title": "\ud800", "content": "x\udc00y"}]'
        )
        assert status == "ok"
        assert entries == [{"title": "�", "content": "x�y"}]
        assert json_decode(r'{"a": "\ud800"}') == {"a": "�"}
        with pytest.raises(Exception) as excinfo:
            json_decode(HUGE_INT)
        assert excinfo.value.__class__.__name__ == "DslValueError"

    def test_standalone_workers_absorb_huge_int(self) -> None:
        from src.backend.integration import ott_script_runner, regex_worker

        assert ott_script_runner._parse_runner_config('{"a": ' + HUGE_INT + "}") == (
            {},
            [],
        )
        import sys

        old_stdin, old_stdout = sys.stdin, sys.stdout
        try:
            sys.stdin = io.StringIO(HUGE_INT)
            sys.stdout = io.StringIO()
            assert regex_worker.main() == 0
            assert json.loads(sys.stdout.getvalue()) == {
                "ok": False,
                "error": "bad_input",
            }
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout
