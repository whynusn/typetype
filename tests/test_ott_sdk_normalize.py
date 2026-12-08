"""OTT SDK 归一化纯核心测试（Phase 3b-part11，不引 integration、不做网络）。"""

from __future__ import annotations

from pathlib import Path

from src.backend.ott_sdk.normalize import (
    _bridge_authority,
    _script_authority,
    local_path_from_file_uri,
    normalize_source,
    normalize_summary,
    redact_url,
    safe_int,
    to_jsdelivr_url,
)


class TestAuthorities:
    def test_script_authority_prefix_and_length(self) -> None:
        authority = _script_authority("https://example.com/a.py")
        assert authority.startswith("script:")
        assert len(authority) == len("script:") + 12

    def test_different_urls_isolated(self) -> None:
        assert _script_authority("https://example.com/a.py") != _script_authority(
            "https://example.com/b.py"
        )
        assert _bridge_authority("https://example.com/api") != _bridge_authority(
            "https://example.com/other"
        )

    def test_script_and_bridge_namespaces_disjoint(self) -> None:
        url = "https://example.com/x"
        assert _script_authority(url).split(":")[0] == "script"
        assert _bridge_authority(url).split(":")[0] == "bridge"


class TestFileUriAndJsdelivr:
    def test_windows_drive_prefix_stripped(self) -> None:
        assert local_path_from_file_uri("file:///C:/data/ott.json") == Path(
            "C:/data/ott.json"
        )

    def test_posix_path_unchanged(self) -> None:
        assert local_path_from_file_uri("file:///tmp/ott.json") == Path("/tmp/ott.json")

    def test_jsdelivr_mapping(self) -> None:
        assert (
            to_jsdelivr_url(
                "https://raw.githubusercontent.com/owner/repo/main/scripts/a.py"
            )
            == "https://cdn.jsdelivr.net/gh/owner/repo@main/scripts/a.py"
        )

    def test_jsdelivr_non_raw_returns_none(self) -> None:
        assert to_jsdelivr_url("https://example.com/a.py") is None

    def test_jsdelivr_short_path_returns_none(self) -> None:
        assert to_jsdelivr_url("https://raw.githubusercontent.com/owner/repo") is None


class TestRedactAndSafeInt:
    def test_redact_drops_path_query_and_port(self) -> None:
        assert redact_url("https://example.com:8443/a?token=secret") == (
            "https://example.com"
        )

    def test_redact_invalid(self) -> None:
        assert redact_url("") == "<invalid-url>"
        assert redact_url("not a url") == "<invalid-url>"

    def test_safe_int_bool_returns_default(self) -> None:
        assert safe_int(True, default=2) == 2
        assert safe_int(False, default=2) == 2

    def test_safe_int_string_and_bad(self) -> None:
        assert safe_int("42") == 42
        assert safe_int("abc", default=7) == 7
        assert safe_int(None, default=1) == 1


class TestNormalizeShapes:
    def test_summary_dual_char_count_and_fallbacks(self) -> None:
        out = normalize_summary(
            {"entry_id": "e1", "charCount": "12", "tags": "not-a-list"},
            "rule:r1",
        )
        assert out["char_count"] == out["charCount"] == 12
        assert out["tags"] == []
        assert out["authority"] == "rule:r1"
        assert out["content_mode"] == "inline"

    def test_summary_explicit_authority_wins(self) -> None:
        out = normalize_summary({"authority": "script:abc"}, "rule:r1")
        assert out["authority"] == "script:abc"

    def test_summary_passes_rights_fields_and_defaults_empty(self) -> None:
        # D4-part2：hub texts/ 摘要自带的 author / license / source 透传；
        # 旧源缺失时回空串，不影响既有形状。
        out = normalize_summary(
            {
                "entry_id": "e1",
                "author": "李白",
                "license": "public-domain",
                "source": "《李白集》",
            },
            "texts.ott-source-hub",
        )
        assert out["author"] == "李白"
        assert out["license"] == "public-domain"
        assert out["source"] == "《李白集》"
        out2 = normalize_summary({"entry_id": "e2"}, "rule:r1")
        assert out2["author"] == ""
        assert out2["license"] == ""
        assert out2["source"] == ""

    def test_source_label_falls_back_to_source_key(self) -> None:
        out = normalize_source({"source_key": "k1", "entry_count": "3"})
        assert out["label"] == "k1"
        assert out["entry_count"] == 3
        assert out["id"] == 0
