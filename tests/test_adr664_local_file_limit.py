"""ADR-664 本地文件有界读取收口测试。

此前本地文件面全量读：40 MiB 练单器文件仅目录列表峰值
574 MiB；file:// JSON 未给上限时无上限（远程同口径 16 MiB
兜底）；file:// 文本先全量读再截断；脚本缓存超下载上限仍
返回（runner 再截断执行）；字提示列表单个坏文件拖死整表。
本文件锁死单点口径（utils.file_read + ott_sdk 内联）与各
迁移面：边读边停、恰好等于上限放行、未给上限回落默认、
超限按既有损坏文件路径吸收。
"""

from __future__ import annotations

import ast
import io
import json
from pathlib import Path

import pytest

from src.backend.integration import file_local_article_repository as article_mod
from src.backend.integration import file_segment_provider as segment_mod
from src.backend.integration import file_trainer_repository as trainer_mod
from src.backend.integration import file_ziti_repository as ziti_mod
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.integration.ott_cached_fetcher import OttCachedFetcher
from src.backend.integration.ott_script_client import SCRIPT_MAX_BYTES, ScriptCache
from src.backend.integration.regex_worker import _run as regex_run
from src.backend.ott_sdk import json_guard
from src.backend.ott_sdk.hub_client import _load_raw_manifest
from src.backend.utils.file_read import (
    MAX_LOCAL_JSON_BYTES,
    FileTooLargeError,
    read_bytes_limited,
    read_stream_limited,
    read_text_limited,
    read_text_prefix,
    resolve_max_bytes,
)
from src.backend.utils.safe_json import bounded_json_load, bounded_json_loads

ROOT = Path(__file__).resolve().parents[1]


class TestFileReadSinglePoint:
    def test_exact_limit_ok_oversize_rejected(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_bytes(b"x" * 100)
        assert read_bytes_limited(p, 100) == b"x" * 100
        with pytest.raises(FileTooLargeError) as exc:
            read_bytes_limited(p, 99)
        assert exc.value.limit == 99
        assert exc.value.observed == 100

    def test_too_large_is_oserror_and_valueerror(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_bytes(b"x" * 10)
        with pytest.raises(OSError):
            read_bytes_limited(p, 1)
        with pytest.raises(ValueError):
            read_bytes_limited(p, 1)

    def test_unset_limit_falls_back(self) -> None:
        assert resolve_max_bytes(0) == MAX_LOCAL_JSON_BYTES
        assert resolve_max_bytes(-3) == MAX_LOCAL_JSON_BYTES
        assert resolve_max_bytes(7) == 7

    def test_text_limited_encoding_and_errors(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_bytes("你好".encode("gbk"))
        assert read_text_limited(p, 100, encoding="gbk") == "你好"
        with pytest.raises(UnicodeDecodeError):
            read_text_limited(p, 100, encoding="utf-8")

    def test_prefix_truncates_without_full_read(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_text("你好世界" * 100, encoding="utf-8")
        assert read_text_prefix(p, 5) == "你好世界你"
        # 截断点落在多字节中间不产半个字符
        assert read_text_prefix(p, 1) == "你"

    def test_prefix_invalid_encoding_still_raises(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_bytes(b"\xff\xfe\xfd")
        with pytest.raises(UnicodeDecodeError):
            read_text_prefix(p, 100)

    def test_stream_limited_text_and_binary(self) -> None:
        assert read_stream_limited(io.StringIO('{"a": 1}'), 100) == '{"a": 1}'
        assert read_stream_limited(io.BytesIO(b'{"a": 1}'), 100) == b'{"a": 1}'
        with pytest.raises(FileTooLargeError):
            read_stream_limited(io.StringIO("x" * 101), 100)
        with pytest.raises(FileTooLargeError):
            read_stream_limited(io.BytesIO(b"x" * 101), 100)


class TestJsonSizeCap:
    def test_bounded_load_oversize_is_json_error(self) -> None:
        big = '{"a": "' + "x" * (MAX_LOCAL_JSON_BYTES + 1) + '"}'
        with pytest.raises(json.JSONDecodeError):
            bounded_json_loads(big)
        with pytest.raises(json.JSONDecodeError):
            json_guard.bounded_json_loads(big)

    def test_bounded_load_stream_oversize_is_json_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import src.backend.utils.safe_json as safe_json_mod

        monkeypatch.setattr(safe_json_mod, "MAX_LOCAL_JSON_BYTES", 10)
        with pytest.raises(json.JSONDecodeError):
            bounded_json_load(io.StringIO('{"a": "0123456789"}'))
        assert bounded_json_load(io.StringIO('{"a": 1}')) == {"a": 1}


class TestLocalFileSurfaces:
    def test_trainer_list_skips_oversize(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(trainer_mod, "MAX_LOCAL_TEXT_BYTES", 100)
        (tmp_path / "big.txt").write_bytes(b"word\n" * 100)
        (tmp_path / "ok.txt").write_text("词\n", encoding="utf-8")
        items = FileTrainerRepository(tmp_path).list_trainers()
        assert [i.trainer_id for i in items] == ["ok"]

    def test_ziti_list_skips_oversize_and_import_rejects(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ziti_mod, "MAX_LOCAL_TEXT_BYTES", 100)
        (tmp_path / "big.txt").write_bytes("字\t提示\n".encode() * 100)
        (tmp_path / "ok.txt").write_text("字\t提示\n", encoding="utf-8")
        schemes = FileZitiRepository(tmp_path).list_schemes()
        assert [s.name for s in schemes] == ["ok"]
        with pytest.raises(ValueError):
            FileZitiRepository(tmp_path / "dst").import_scheme(
                str(tmp_path / "big.txt")
            )

    def test_local_json_unset_limit_not_unlimited(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import src.backend.integration.ott_cached_fetcher as fetcher_mod

        monkeypatch.setattr(fetcher_mod, "DEFAULT_MAX_RESPONSE_BYTES", 100)
        p = tmp_path / "big.json"
        p.write_text('{"a": "' + "x" * 200 + '"}', encoding="utf-8")
        assert OttCachedFetcher._read_local_json(p.as_uri(), max_bytes=0) is None
        ok = tmp_path / "ok.json"
        ok.write_text('{"a": 1}', encoding="utf-8")
        assert OttCachedFetcher._read_local_json(ok.as_uri()) == {"a": 1}

    def test_local_text_truncate_semantics_preserved(self, tmp_path: Path) -> None:
        p = tmp_path / "a.txt"
        p.write_text("0123456789" * 100, encoding="utf-8")
        assert OttCachedFetcher._read_local_text(p.as_uri(), max_bytes=4) == "0123"

    def test_hub_local_manifest_oversize_rejected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import src.backend.ott_sdk.hub_client as hub_mod

        monkeypatch.setattr(hub_mod, "_LOCAL_MANIFEST_MAX_BYTES", 100)
        p = tmp_path / "ott-repo.json"
        p.write_text('{"a": "' + "x" * 200 + '"}', encoding="utf-8")
        assert _load_raw_manifest(p.as_uri(), lambda url: None) is None

    def test_script_cache_oversize_treated_as_no_cache(self, tmp_path: Path) -> None:
        cache = ScriptCache(tmp_path, http_client=None)  # type: ignore[arg-type]
        path = cache.cache_path("k")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * (SCRIPT_MAX_BYTES + 1))
        assert cache._read_cache("k") is None
        path.write_text("print(1)\n", encoding="utf-8", newline="\n")
        assert cache._read_cache("k") == "print(1)\n"

    def test_article_full_content_bounded_segment_still_works(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(article_mod, "MAX_LOCAL_TEXT_BYTES", 100)
        (tmp_path / "长文.txt").write_text("字" * 500, encoding="utf-8")
        repo = FileLocalArticleRepository(tmp_path)
        article_id = repo.make_article_id("长文.txt")
        with pytest.raises(FileTooLargeError):
            repo.load_article_content(article_id)
        assert repo.load_article_segment(article_id, 0, 10) == "字" * 10

    def test_segment_threshold_clamped_to_index_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(segment_mod, "_SMALL_FILE_MAX_CHARS", 10)
        p = tmp_path / "a.txt"
        p.write_text("字" * 500, encoding="utf-8")
        provider = FileSegmentProvider(p, small_file_threshold=10**12)
        assert provider.get_segment(0, 5) == "字" * 5
        assert provider._text is None  # 走索引分段，不全量物化
        assert provider._index

    def test_regex_repl_oversize_rejected(self) -> None:
        result = regex_run("a", "a", "replace", "x" * 10_001)
        assert result == {"ok": False, "error": "input_too_large"}


class TestInventoryLock:
    def test_no_unbounded_read_text_in_src(self) -> None:
        """src 内不许再出现 read_text/read_bytes/readAll 全量读。"""
        offenders: list[str] = []
        for path in (ROOT / "src" / "backend").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in ("read_text", "read_bytes", "readAll"):
                        offenders.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}:{node.func.attr}"
                        )
        assert offenders == []

    def test_no_unbounded_stdin_read_in_workers(self) -> None:
        for rel in (
            "src/backend/integration/regex_worker.py",
            "src/backend/integration/ott_script_runner.py",
        ):
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "read"
                    and isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr == "stdin"
                ):
                    assert node.args, f"{rel}:{node.lineno} stdin.read() 无参"
