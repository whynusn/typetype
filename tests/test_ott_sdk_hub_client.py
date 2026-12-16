"""OTT SDK 组装订阅客户端测试（Phase 3b-part50）。

只引 ott_sdk.hub_client，不引 integration、不做真实网络：抓取一律
替身注入；file:// 订阅用 tmp_path 写 manifest；签名用现场生成的
Ed25519 密钥对原始 manifest 签名（验签口径必须是原始 dict，见
AGENTS.md 陷阱：归一化 dict 验签必失败）。
"""

import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.ott_sdk.hub_client import InstanceClient, subscribe


def _canonical(manifest: dict) -> bytes:
    stripped = {k: v for k, v in manifest.items() if k != "trust"}
    return json.dumps(
        stripped, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _signed_manifest(tmp_path, sources, requires=None):
    key = Ed25519PrivateKey.generate()
    pubkey = key.public_key().public_bytes_raw().hex()
    manifest = {
        "protocol": "ott-repo",
        "version": "1.1",
        "type": "repository",
        "repo_id": "test.hub",
        "name": "Test Hub",
        "mirrors": [{"url": "https://example.com/ott-repo.json", "priority": 1}],
        "sources": sources,
        "trust": {"pubkey": pubkey, "signature": ""},
    }
    if requires is not None:
        manifest["requires"] = requires
    signature = key.sign(_canonical(manifest)).hex()
    manifest["trust"]["signature"] = signature
    path = tmp_path / "ott-repo.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return f"file://{path}", pubkey


def _instance_source():
    return {
        "type": "ott-instance",
        "authority": "demo",
        "label": "Demo",
        "endpoints": [
            {"url": "https://demo.example", "profile": "static", "priority": 1}
        ],
        "default_enabled": True,
    }


def _static_fetchers():
    def fetch_json(url: str):
        if url.endswith("/entries.json"):
            return {
                "entries": [
                    {
                        "entry_id": "e1",
                        "title": "T1",
                        "preview": "P1",
                        "current_revision_id": "v1",
                    }
                ]
            }
        if url.endswith("/entries/e1.json"):
            return {"entry_id": "e1", "title": "T1", "content": "hello"}
        return None

    def fetch_text(url: str):
        if url.endswith("/segments/v1/1.txt"):
            return "hello world"
        return None

    return fetch_json, fetch_text


def test_subscribe_file_manifest_verifies_raw_signature_and_lists_sources(tmp_path):
    url, pubkey = _signed_manifest(tmp_path, [_instance_source()])
    sub = subscribe(url)
    assert sub is not None
    assert sub.repo_id == "test.hub"
    assert sub.signature_valid is True
    # 首次固定公钥：TOFU 绝不自动 verified，必须 pending 待用户确认。
    assert sub.trust_decision.verdict == "pending_new_key"
    assert sub.trust_decision.next_pinned_pubkey == pubkey
    assert sub.incompatibility is None
    assert [s["type"] for s in sub.sources()] == ["ott-instance"]
    assert [c.authority for c in sub.instances()] == ["demo"]
    assert sub.instance("demo") is not None
    assert sub.instance("missing") is None


def test_subscribe_rejects_invalid_manifest_and_missing_file(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"protocol": "nope"}), encoding="utf-8")
    assert subscribe(f"file://{bad}") is None
    assert subscribe(f"file://{tmp_path}/nope.json") is None
    assert (
        subscribe("https://example.com/ott-repo.json", fetch_json=lambda url: None)
        is None
    )


def test_subscribe_unsigned_manifest_is_unverified_not_failed(tmp_path):
    manifest = {
        "protocol": "ott-repo",
        "version": "1.1",
        "type": "repository",
        "repo_id": "test.hub",
        "name": "Test Hub",
        "mirrors": [{"url": "https://example.com/ott-repo.json", "priority": 1}],
        "sources": [],
    }
    path = tmp_path / "ott-repo.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    sub = subscribe(f"file://{path}")
    assert sub is not None
    assert sub.signature_valid is False
    assert sub.trust_decision.verdict == "unverified"


def test_subscribe_tampered_signature_is_failed(tmp_path):
    url, _ = _signed_manifest(tmp_path, [])
    path = tmp_path / "ott-repo.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["name"] = "Tampered"
    path.write_text(json.dumps(data), encoding="utf-8")
    sub = subscribe(url)
    assert sub is not None
    assert sub.signature_valid is False
    assert sub.trust_decision.verdict == "failed"


def test_incompatible_repo_lists_no_instances(tmp_path):
    url, _ = _signed_manifest(
        tmp_path, [_instance_source()], requires={"ott_core": ">=99"}
    )
    sub = subscribe(url)
    assert sub is not None
    assert sub.incompatibility is not None
    assert sub.instances() == []


def test_instance_static_entries_entry_and_segment():
    fetch_json, fetch_text = _static_fetchers()
    client = InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": "static", "priority": 1}],
        fetch_json,
        fetch_text,
    )
    entries = client.list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["e1"]
    assert entries[0]["authority"] == "demo"
    assert client.get_entry("e1") == {
        "entry_id": "e1",
        "title": "T1",
        "content": "hello",
    }
    segment = client.get_segment("e1", "v1", 1)
    assert segment is not None
    assert segment["content"] == "hello world"
    assert segment["start_char"] == 0
    assert segment["content_hash"].startswith("sha256:")
    assert client.get_entry("missing") is None


def test_instance_service_pagination_interruption_falls_back_to_static():
    calls = {"n": 0}

    def fetch_json(url: str):
        calls["n"] += 1
        if "/ott/v1/entries" in url:
            if calls["n"] == 1:
                return {"entries": [{"entry_id": "e1"}], "pages": 3}
            return None  # 第二页失败：半截列表不得当完整结果
        if url.endswith("/entries.json"):
            return {"entries": [{"entry_id": "s1"}]}
        return None

    client = InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": None, "priority": 1}],
        fetch_json,
        lambda url: None,
    )
    entries = client.list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["s1"]


def test_instance_fetcher_exception_is_failure_not_crash():
    def boom(url: str):
        raise RuntimeError("network down")

    client = InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": "static", "priority": 1}],
        boom,
        boom,
    )
    assert client.list_entries() is None
    assert client.get_segment("e1", "v1", 1) is None


def test_mini_client_runs_against_fixtures(tmp_path):
    """mini-client 脚本可直接运行：订阅 fixture hub + 拉取 fixture 静态实例条目。"""
    import subprocess
    import sys
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "docs" / "examples" / "ott-sdk-mini-client" / "main.py"
    hub_url = f"file://{repo_root / 'tests' / 'fixtures' / 'hub' / 'ott-repo.json'}"
    instance_url = f"file://{repo_root / 'tests' / 'fixtures' / 'ott-static'}"
    result = subprocess.run(
        [sys.executable, str(script), hub_url, instance_url],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    assert "OTT Source Hub" in result.stdout
    assert "经典中文短句练习" in result.stdout
