"""ADR-660 非有限数收口测试。

JSON 默认接受 NaN/Infinity 常量、1e999 溢出成 inf，QML/JS 数字
同理。此前各 _safe_int 只捕 (TypeError, ValueError)，int(inf) 的
OverflowError 崩启动/崩槽；_safe_float 放行 NaN/inf 毒化比较、
排序与落盘。本文件锁死单点口径与各迁移面，并以 AST 盘点锁死
「转换调用只捕 TypeError/ValueError」形态回潮。
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path

import pytest

from src.backend.utils.safe_numbers import (
    clamp_finite_int,
    finite_float,
    finite_int,
    is_finite_number,
)

INF = float("inf")
NAN = float("nan")
HUGE = 10**400
SRC = Path(__file__).resolve().parent.parent / "src"


class TestSafeNumbers:
    def test_finite_int_rejects_non_finite(self) -> None:
        assert finite_int(INF, 7) == 7
        assert finite_int(-INF, 7) == 7
        assert finite_int(NAN, 7) == 7
        assert finite_int(json.loads("1e999"), 7) == 7
        assert finite_int("inf", 7) == 7
        assert finite_int(None, 7) == 7
        assert finite_int("", 7) == 7
        assert finite_int("oops", 7) == 7
        assert finite_int([1], 7) == 7

    def test_finite_int_preserves_existing_semantics(self) -> None:
        assert finite_int(3.9, 7) == 3
        assert finite_int(-3.9, 7) == -3
        assert finite_int("42", 7) == 42
        assert finite_int(True, 7) == 1
        assert finite_int(HUGE, 7) == HUGE  # 任意精度 int 不钳制（种子语义）

    def test_finite_float_rejects_non_finite(self) -> None:
        assert finite_float(INF, 1.5) == 1.5
        assert finite_float(NAN, 1.5) == 1.5
        assert finite_float("nan", 1.5) == 1.5
        assert finite_float(HUGE, 1.5) == 1.5  # float(超大 int) 溢出
        assert finite_float(None, 1.5) == 1.5
        assert finite_float(2, 1.5) == 2.0
        assert finite_float("3.25", 1.5) == 3.25

    def test_clamp_finite_int(self) -> None:
        assert clamp_finite_int(INF, 1, 10, 5) == 10
        assert clamp_finite_int(-INF, 1, 10, 5) == 1
        assert clamp_finite_int(NAN, 1, 10, 5) == 5
        assert clamp_finite_int("oops", 1, 10, 5) == 5
        assert clamp_finite_int(99, 1, 10, 5) == 10
        assert clamp_finite_int(0, 1, 10, 5) == 1

    def test_is_finite_number(self) -> None:
        assert is_finite_number(3)
        assert is_finite_number(3.5)
        assert not is_finite_number(INF)
        assert not is_finite_number(NAN)
        assert not is_finite_number(HUGE)
        assert not is_finite_number(True)
        assert not is_finite_number("3")


class TestConfig:
    def test_from_dict_poisoned_numbers_do_not_crash(self) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        config = RuntimeConfig._from_dict(
            json.loads(
                '{"schema_version": 2,'
                ' "ott": {"cache_ttl_seconds": 1e999,'
                '         "max_content_bytes": NaN},'
                ' "ai": {"timeout": NaN, "max_chars": Infinity},'
                ' "weak_practice": {"char_count": NaN, "seed": Infinity},'
                ' "score_text": {"slow_chars_limit": Infinity},'
                ' "wenlai": {"length": Infinity, "user_id": NaN}}'
            )
        )
        assert config.ott.cache_ttl_seconds == 3600
        assert config.ott.max_content_bytes == 1_048_576
        assert config.ai.timeout == 30.0
        assert config.ai.max_chars == 300
        assert config.weak_practice.char_count == 10
        assert config.weak_practice.seed == -1
        assert config.score_text.slow_chars_limit == 10
        assert config.wenlai.length == 0
        assert config.wenlai.user_id == 0

    def test_dataclass_post_init_direct(self) -> None:
        from src.backend.config.runtime_config import (
            AiConfig,
            ScoreTextConfig,
            WeakPracticeConfig,
        )

        assert AiConfig(timeout=NAN).timeout == 30.0
        assert AiConfig(timeout=INF).timeout == 30.0
        assert ScoreTextConfig(slow_chars_limit=INF).slow_chars_limit == 10
        weak = WeakPracticeConfig(char_count=NAN, seed=INF)
        assert weak.char_count == 10
        assert weak.seed == -1
        assert WeakPracticeConfig(char_count=INF).char_count == 50

    def test_safe_bool_nan_falls_back(self) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        assert RuntimeConfig._safe_bool(NAN, True) is True
        assert RuntimeConfig._safe_bool(INF, False) is False
        assert RuntimeConfig._safe_bool(HUGE) is True
        assert RuntimeConfig._safe_bool(0) is False


class TestGatewaysAndStores:
    def test_history_gateway_safe_numbers(self) -> None:
        from src.backend.application.gateways.typing_history_gateway import (
            TypingHistoryGateway,
        )

        assert TypingHistoryGateway._safe_int(INF) == 0
        assert TypingHistoryGateway._safe_int(NAN) == 0
        assert TypingHistoryGateway._safe_float(INF) == 0.0
        assert TypingHistoryGateway._safe_float(NAN) == 0.0
        assert TypingHistoryGateway._safe_time_seconds(INF) == 0.0
        assert TypingHistoryGateway._safe_time_seconds(HUGE) == 0.0
        assert TypingHistoryGateway._safe_time_seconds(12.5) == 12.5

    def test_totals_and_history_store(self) -> None:
        from src.backend.application.gateways.typing_totals_gateway import (
            TypingTotalsGateway,
        )
        from src.backend.integration.json_typing_history_store import (
            JsonTypingHistoryStore,
        )

        assert TypingTotalsGateway._safe_int(INF) == 0
        assert JsonTypingHistoryStore._safe_int(NAN, 9) == 9

    def test_wenlai_provider(self) -> None:
        from src.backend.integration.wenlai_provider import WenlaiProvider

        assert WenlaiProvider._safe_int({"n": INF}, "n") == 0
        assert WenlaiProvider._safe_float({"n": NAN}, "n") == 0.0

    def test_bridge_record_char_count(self) -> None:
        from src.backend.presentation.bridge import Bridge

        assert Bridge._safe_record_char_count({"charNum": INF}) == 0
        assert Bridge._safe_record_char_count({"charNum": 12}) == 12

    def test_catalog_entry_int(self) -> None:
        # ADR-723: 私有 _int 已收敛到 models._shape.count 单点
        from src.backend.models._shape import count

        assert count(INF) == 0
        assert count(NAN) == 0
        assert count(2.0) == 2
        assert count(2.9) == 0  # ADR-723: 非整数 float 不截断冒充计数

    def test_source_status_poisoned_failures(self, tmp_path: Path) -> None:
        from src.backend.integration.source_status_store import SourceStatusStore

        store = SourceStatusStore(tmp_path)
        store.update("a", state="failed")
        (status_file,) = (tmp_path / "source_status").glob("*.json")
        status_file.write_text(
            json.dumps({"authority": "a", "consecutive_failures": INF}),
            encoding="utf-8",
        )
        store.update("a", state="failed", checked_at=NAN)
        record = store.get("a")
        assert record["consecutive_failures"] == 1
        assert math.isfinite(record["last_checked_at"])

    def test_char_stats_snapshot_huge_ms_rejected_not_crash(self) -> None:
        from src.backend.domain.services.char_stats_sync import snapshot_from_dict

        payload = {
            "schema_version": 1,
            "entries": [
                {
                    "ch": "的",
                    "charCount": 1,
                    "errorCharCount": 0,
                    "totalMs": HUGE,
                    "minMs": 0.0,
                    "maxMs": 0.0,
                    "lastSeen": "2026-12-09 00:00:00",
                }
            ],
        }
        with pytest.raises(ValueError):
            snapshot_from_dict(payload)


class TestOttSdk:
    def test_rule_and_script_gate(self) -> None:
        from src.backend.ott_sdk.rule import parse_page_int
        from src.backend.ott_sdk.script_gate import classify_script_api_level

        assert parse_page_int(INF) is None
        assert parse_page_int(3) == 3
        assert classify_script_api_level(INF, 3) == "invalid"

    def test_manifest_endpoint_priority(self) -> None:
        from src.backend.ott_sdk.manifest import _normalize_endpoints

        result = _normalize_endpoints([{"url": "https://example.com", "priority": INF}])
        assert result[0]["priority"] == 1

    def test_snapshot_schedule_nan_timestamp_is_due(self) -> None:
        from src.backend.ott_sdk.snapshot_schedule import is_catalog_due

        snaps = [{"last_checked_at": NAN, "captured_at": NAN}]
        assert is_catalog_due(
            snaps, {"last_checked_at": NAN}, "interval", 60, 60, 1000.0
        )

    def test_snapshot_materialize_nan_captured_at(self) -> None:
        from src.backend.ott_sdk.snapshot_materialize import next_captured_at

        existing = {"snap_fingerprint": "fp", "captured_at": NAN}
        assert next_captured_at({}, existing, "fp", 123.0) == 123.0
        existing_ok = {"snap_fingerprint": "fp", "captured_at": 42.0}
        assert next_captured_at({}, existing_ok, "fp", 123.0) == 42.0

    def test_pipeline_request_body(self) -> None:
        from src.backend.ott_sdk.pipeline import normalize_request_body

        assert normalize_request_body({"a": INF}) is None
        assert normalize_request_body(NAN) is None
        assert normalize_request_body(3) == "3"
        assert normalize_request_body({"a": 1}) == '{"a": 1}'

    def test_dsl_json_codec(self) -> None:
        from src.backend.ott_sdk.dsl_encode import json_decode, json_encode
        from src.backend.ott_sdk.dsl_value import DslValueError

        with pytest.raises(DslValueError):
            json_decode('{"a": NaN}')
        with pytest.raises(DslValueError):
            json_decode("[1e999]")
        with pytest.raises(DslValueError):
            json_encode({"a": INF})
        assert json_decode('{"a": 1.5}') == {"a": 1.5}


def test_no_conversion_catching_only_type_and_value_error() -> None:
    """AST 盘点：int()/float() 转换的 except 必须含 OverflowError。

    int(inf) 抛 OverflowError、float(超大 int) 同理；只捕
    (TypeError, ValueError) 的转换点是 ADR-660 修掉的崩溃形态，
    新代码应走 utils.safe_numbers 单点或补齐捕获。
    """
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue

            # 只看 try 体直属语句里的转换：嵌套 try 里的转换由内层
            # handler 负责，外层 handler 不重复计。
            def _direct(node_: ast.AST) -> list[ast.AST]:
                found: list[ast.AST] = []
                for child in ast.iter_child_nodes(node_):
                    if isinstance(
                        child, (ast.Try, ast.FunctionDef, ast.AsyncFunctionDef)
                    ):
                        continue
                    found.append(child)
                    found.extend(_direct(child))
                return found

            converts = any(
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Name)
                and sub.func.id in ("int", "float")
                for stmt in node.body
                for sub in [stmt, *_direct(stmt)]
            )
            if not converts:
                continue
            for handler in node.handlers:
                names = (
                    {
                        sub.id
                        for sub in ast.walk(handler.type)
                        if isinstance(sub, ast.Name)
                    }
                    if handler.type
                    else set()
                )
                if {"TypeError", "ValueError"} <= names and (
                    "OverflowError" not in names and "Exception" not in names
                ):
                    offenders.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert offenders == []
