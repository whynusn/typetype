"""ADR-704：repo manifest 远端形状收口测试。"""

import copy

import pytest

from src.backend.ott_sdk.manifest import validate_repo_manifest


def _manifest(**overrides):
    data = {
        "protocol": "ott-repo",
        "version": "1",
        "type": "repository",
        "repo_id": "io.example.repo",
        "name": "示例仓",
        "mirrors": [{"url": "https://example.org/ott-repo.json", "priority": 1}],
        "sources": [
            {
                "type": "ott-instance",
                "authority": "example.org",
                "label": "示例源",
                "endpoints": [{"url": "https://example.org", "priority": 1}],
                "default_enabled": True,
            }
        ],
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize(
    ("priority", "expected"),
    [
        ("²", 1),  # isdigit 为真但 int() 抛错（原崩点）
        ("9" * 5000, 10**6),  # 撞 int 转换上限（原崩点）
        (10**400, 10**6),
        (True, 1),
        (-5, 1),
        ("3", 3),
        (2.0, 2),
        (float("nan"), 1),
        (float("inf"), 1),
        ([1], 1),
        (None, 1),
    ],
)
def test_mirror_priority_poisoned(priority, expected):
    data = _manifest(
        mirrors=[{"url": "https://example.org/m.json", "priority": priority}]
    )
    assert validate_repo_manifest(data)["mirrors"][0]["priority"] == expected


def test_endpoint_priority_same_single_point():
    data = _manifest()
    data["sources"][0]["endpoints"] = [
        {"url": "https://a.example.org", "priority": "²"},
        {"url": "https://b.example.org", "priority": 10**400},
    ]
    endpoints = validate_repo_manifest(data)["sources"][0]["endpoints"]
    assert [e["priority"] for e in endpoints] == [1, 10**6]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("false", False), ("0", False), (0, False), ("true", True), ([], True)],
)
def test_default_enabled_string_forms(value, expected):
    data = _manifest()
    data["sources"][0]["default_enabled"] = value
    assert validate_repo_manifest(data)["sources"][0]["default_enabled"] is expected


def test_requires_credentials_and_trust_required_string_forms():
    data = _manifest(
        trust={"required": "false"},
        sources=[
            {
                "type": "ott-bridge",
                "bridge_kind": "wenlai",
                "endpoint": "https://example.org",
                "requires_credentials": "false",
                "default_enabled": "0",
            }
        ],
    )
    result = validate_repo_manifest(data)
    assert result["trust"]["required"] is False
    assert result["sources"][0]["requires_credentials"] is False
    assert result["sources"][0]["default_enabled"] is False


def test_container_text_fields_not_garbage():
    result = validate_repo_manifest(
        _manifest(
            description={"a": 1},
            license={"a": 1},
            updated_at=["x"],
            expires_at={"t": 1},
            snapshot_hash=["h"],
        )
    )
    assert result["description"] == ""
    assert result["license"] == ""
    assert result["updated_at"] == ""
    assert result["expires_at"] == ""
    assert result["snapshot_hash"] == ""


def test_label_container_falls_back_to_identity():
    data = _manifest()
    data["sources"][0]["label"] = ["标签"]
    assert validate_repo_manifest(data)["sources"][0]["label"] == "example.org"


@pytest.mark.parametrize(
    ("value", "expected"), [(10**400, 10**15), (True, 0), (1000, 1000)]
)
def test_max_entries_clamped(value, expected):
    assert (
        validate_repo_manifest(_manifest(max_entries=value))["max_entries"] == expected
    )


def test_identity_overlong_rejected_not_truncated():
    assert validate_repo_manifest(_manifest(repo_id="r" * 100_000)) is None
    assert validate_repo_manifest(_manifest(version="1" * 100)) is None
    data = _manifest()
    data["sources"][0]["authority"] = "a" * 100_000
    assert validate_repo_manifest(data)["sources"] == []


def test_trust_and_revocations_overlong_dropped():
    result = validate_repo_manifest(
        _manifest(
            trust={"signature": "s" * 100_000, "pubkey": "p" * 100_000},
            revocations=[{"content_hash": "h" * 100_000, "pubkey": "k" * 100_000}],
        )
    )
    assert "signature" not in result["trust"]
    assert "pubkey" not in result["trust"]
    assert result["revocations"] == []


def test_url_overlong_dropped():
    data = _manifest(mirrors=[{"url": "https://e.org/" + "x" * 5000, "priority": 1}])
    assert validate_repo_manifest(data) is None


def test_script_permissions_and_checksum_bounded():
    data = _manifest(
        sources=[
            {
                "type": "ott-script",
                "url": "https://example.org/s.py",
                "checksum": "c" * 100_000,
                "permissions": {"network": ["ok.example.org", "x" * 5000]},
                "rights": {"min_api_level": 10**400},
            }
        ]
    )
    source = validate_repo_manifest(data)["sources"][0]
    assert source["checksum"] == ""
    assert source["permissions"]["network"] == ["ok.example.org"]
    assert source["rights"]["min_api_level"] == 10**6


def test_legal_manifest_unchanged():
    data = _manifest(
        description="描述",
        license="CC-BY",
        updated_at="2026-12-11",
        max_entries=1000,
        trust={"signature": "ab" * 64, "pubkey": "cd" * 32, "required": True},
    )
    snapshot = copy.deepcopy(data)
    result = validate_repo_manifest(data)
    assert result["description"] == "描述"
    assert result["license"] == "CC-BY"
    assert result["max_entries"] == 1000
    assert result["trust"] == snapshot["trust"]
    assert result["sources"][0]["authority"] == "example.org"
    assert data == snapshot  # 输入不被改动
