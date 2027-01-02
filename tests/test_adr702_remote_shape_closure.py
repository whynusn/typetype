"""ADR-702：LLM 流式三格式 / 更新版本与资产的远端形状收口测试。"""

import json
from unittest.mock import MagicMock

from src.backend.integration.llm_text_provider import LlmTextProvider
from src.backend.integration.update_checker import (
    UpdateChecker,
    _direct_download_url,
    _parse_version,
    _version_gt,
)


def _provider(api_format: str, lines: list[str], max_chars: int = 200):
    client = MagicMock()
    client.stream.return_value = iter(lines)
    return LlmTextProvider(
        api_client=client,
        api_key_provider=lambda: "k",
        base_url="https://api.example.com",
        model="m",
        api_format=api_format,
        max_chars=max_chars,
    )


def _frames(*objs) -> list[str]:
    return [json.dumps(obj) for obj in objs]


# ---- LLM 流式形状 ----


def test_chat_poisoned_frames_skipped_stream_continues():
    provider = _provider(
        "openai_chat",
        _frames(
            [1, 2],
            {"choices": ["x"]},
            {"choices": [{"delta": ["x"]}]},
            {"choices": [{"delta": {"content": ["你"]}}]},
            {"choices": [{"delta": {"content": 123}}]},
            {"choices": [{"delta": {"content": "好"}}]},
        ),
    )
    assert list(provider.generate_text_stream(["好"])) == ["好"]


def test_response_poisoned_frames_skipped():
    provider = _provider(
        "openai_response",
        _frames(
            [1],
            "hi",
            {"type": "response.output_text.delta", "delta": 123},
            {"type": "response.output_text.delta", "delta": ["你"]},
            {"type": "response.output_text.delta", "delta": "你"},
        ),
    )
    assert list(provider.generate_text_stream(["你"])) == ["你"]


def test_anthropic_poisoned_frames_skipped():
    provider = _provider(
        "anthropic",
        _frames(
            "hi",
            {"type": "content_block_delta", "delta": ["x"]},
            {
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": ["你"]},
            },
            {
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": "你"},
            },
        ),
    )
    assert list(provider.generate_text_stream(["你"])) == ["你"]


def test_stream_total_budget_bounds_huge_chunk_and_stops():
    provider = _provider(
        "openai_chat",
        _frames(
            {"choices": [{"delta": {"content": "你" * 100000}}]},
            {"choices": [{"delta": {"content": "好"}}]},
        ),
        max_chars=200,
    )
    chunks = list(provider.generate_text_stream(["你"]))
    assert chunks == ["你" * (200 * 4 + 1024)]


def test_stream_budget_accumulates_across_chunks():
    provider = _provider(
        "openai_response",
        _frames(
            {"type": "response.output_text.delta", "delta": "你" * 1000},
            {"type": "response.output_text.delta", "delta": "好" * 1000},
            {"type": "response.output_text.delta", "delta": "世"},
        ),
        max_chars=200,
    )
    chunks = list(provider.generate_text_stream(["你"]))
    assert "".join(chunks) == "你" * 1000 + "好" * (200 * 4 + 1024 - 1000)


# ---- 版本解析 ----


def test_version_huge_segment_clamped_not_raising():
    assert _version_gt("9" * 5000 + ".0.0", "1.0.0")
    assert _parse_version("9" * 5000 + ".0.0")[0][0] == 1_000_000_000
    assert _parse_version("0001.02.3")[0] == (1, 2, 3)


def test_version_non_ascii_digits_not_raising():
    assert _parse_version("1².0.0")[0] == (1, 0, 0)
    assert not _version_gt("١.0.0", "0.0.1")


def test_version_huge_prerelease_numeric_compared_exactly():
    assert _version_gt("1.0.0-rc." + "9" * 5000, "1.0.0-rc.1")
    assert _version_gt("1.0.0-rc.10", "1.0.0-rc.2")
    assert not _version_gt("1.0.0-rc.02", "1.0.0-rc.2")
    assert len(_parse_version("1.0.0-" + "a." * 1000 + "a")[1]) == 32


def test_check_poisoned_tag_falls_through_to_none():
    checker = UpdateChecker(
        fetch_json=lambda url: {
            "tag_name": "v" + "9" * 5000 + ".0.0",
            "assets": [],
            "body": "x",
        },
        manifest_urls=[],
    )
    assert checker.check_for_update() is None


def test_check_assets_and_notes_bounded():
    release = {
        "tag_name": "v99.0.0",
        "assets": [
            {"name": "a.zip", "browser_download_url": ["x"]},
            {"name": "n" * 100000, "url": "https://x/y"},
            {"name": "b.zip", "url": {"x": 1}},
            {"name": "c.zip", "url": "https://x/" + "y" * 5000},
        ]
        + [{"name": f"f{i}.zip", "url": "https://x/y"} for i in range(100)],
        "body": "b" * 200000,
    }
    checker = UpdateChecker(fetch_json=lambda url: release, manifest_urls=[])
    info = checker.check_for_update()
    assert info is not None
    assert len(info.release_notes) == 128 * 1024
    assert len(info.assets) <= 64
    by_name = {a["name"]: a for a in info.assets}
    assert by_name["a.zip"]["url"] == ""
    assert by_name["b.zip"]["url"] == ""
    assert by_name["c.zip"]["url"] == ""
    assert all(len(a["name"]) <= 512 for a in info.assets)


def test_direct_download_url_quotes_segments():
    assert _direct_download_url("0.5.0", "typetype-linux-amd64.tar.gz") == (
        "https://github.com/whynusn/typetype/releases/download/"
        "v0.5.0/typetype-linux-amd64.tar.gz"
    )
    url = _direct_download_url("v1.0.0/../x", "a b?c#d.zip")
    assert url.endswith("/v1.0.0%2F..%2Fx/a%20b%3Fc%23d.zip")
