"""D4-part1：L1 社区文本库（ott-source-hub texts/）的客户端接入。

只引 ott_sdk.hub_client，不引 integration、不做真实网络：
订阅 live hub manifest（file://，兄弟仓在场时才跑），抓取用替身注入——
三个端点基 URL（Pages / jsDelivr / raw）映射到兄弟仓本地 texts/ 目录，
证明客户端不改生产代码即可消费 hub 生成的 Static Profile：
订阅 → instances() → list_entries → get_entry（含 content_hash 核对）。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.backend.ott_sdk.hub_client import subscribe

HUB_ROOT = Path(__file__).resolve().parents[1].parent / "ott-source-hub"
LIVE_MANIFEST = HUB_ROOT / "ott-repo.json"
TEXTS_DIR = HUB_ROOT / "texts"
OTT_ROOT = Path(__file__).resolve().parents[1].parent / "open-typing-texts"

pytestmark = pytest.mark.skipif(
    not LIVE_MANIFEST.exists(),
    reason="ott-source-hub 兄弟仓未克隆，跳过文本库接入测试",
)

ENDPOINT_BASES = [
    "https://whynusn.github.io/ott-source-hub/texts/",
    "https://cdn.jsdelivr.net/gh/whynusn/ott-source-hub@main/texts/",
    "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/texts/",
]


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _fake_fetchers(fail_first_base: str | None = None):
    """把三通道基 URL 映射到本地 texts/：读真实生成的 profile 文件。"""

    def _local_path(url: str) -> Path | None:
        for base in ENDPOINT_BASES:
            if url.startswith(base):
                if fail_first_base is not None and base == fail_first_base:
                    return None
                return TEXTS_DIR / url[len(base) :]
        return None

    def fetch_json(url: str):
        path = _local_path(url)
        if path is None or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None
        return data if isinstance(data, dict) else None

    def fetch_text(url: str):
        path = _local_path(url)
        if path is None or not path.exists():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except (ValueError, OSError):
            return None

    return fetch_json, fetch_text


def _subscribe_with_texts():
    fetch_json, fetch_text = _fake_fetchers()
    sub = subscribe(
        f"file://{LIVE_MANIFEST}", fetch_json=fetch_json, fetch_text=fetch_text
    )
    assert sub is not None, "live hub manifest 订阅失败"
    return sub


def test_texts_library_instance_listed_in_manifest():
    sub = _subscribe_with_texts()
    instances = [s for s in sub.sources() if s["type"] == "ott-instance"]
    assert len(instances) == 1
    source = instances[0]
    assert source["authority"] == "texts.ott-source-hub"
    assert source["label"] == "社区文本库（静态）"
    assert [e["priority"] for e in source["endpoints"]] == [1, 2, 3]
    assert all(e["profile"] == "static" for e in source["endpoints"])
    assert [e["url"] for e in source["endpoints"]] == [
        base.rstrip("/") for base in ENDPOINT_BASES
    ]


def test_texts_library_lists_pilot_texts():
    sub = _subscribe_with_texts()
    assert len(sub.instances()) == 1
    client = sub.instances()[0]
    assert client.authority == "texts.ott-source-hub"
    entries = client.list_entries()
    assert entries is not None
    by_id = {e["entry_id"]: e for e in entries}
    assert set(by_id) == {"jingyesi", "dengguangquelou", "chunxiao"}
    assert by_id["jingyesi"]["title"] == "静夜思"
    assert by_id["dengguangquelou"]["title"] == "登鹳雀楼"
    assert by_id["chunxiao"]["title"] == "春晓"
    assert by_id["jingyesi"]["char_count"] == 25
    assert by_id["jingyesi"]["content_mode"] == "inline"
    # revision 与本地生成的 entries.json 一致（内容派生）
    expected = {
        e["entry_id"]: e["current_revision_id"]
        for e in _load_json(TEXTS_DIR / "entries.json")["entries"]
    }
    assert by_id["jingyesi"]["current_revision_id"] == expected["jingyesi"]
    # D4-part2：摘要透传权利字段（ADR-420 §4 未决项收口），与 entries.json 一致。
    for entry_id, author in (
        ("jingyesi", "李白"),
        ("dengguangquelou", "王之涣"),
        ("chunxiao", "孟浩然"),
    ):
        assert by_id[entry_id]["author"] == author
        assert by_id[entry_id]["license"] == "public-domain"
        assert by_id[entry_id]["source"]
        assert by_id[entry_id]["source"].startswith("《")


def test_texts_library_entry_detail_matches_body_and_hash():
    sub = _subscribe_with_texts()
    client = sub.instances()[0]
    detail = client.get_entry("jingyesi")
    assert detail is not None
    assert detail["title"] == "静夜思"
    assert detail["content"] == "床前明月光，疑是地上霜。\n举头望明月，低头思故乡。"
    assert (
        detail["content_hash"]
        == "sha256:" + hashlib.sha256(detail["content"].encode("utf-8")).hexdigest()
    )
    assert detail["author"] == "李白"
    assert detail["license"] == "public-domain"
    assert detail["source"].startswith("《李白集》")
    assert client.get_entry("不存在的id") is None


def test_texts_library_rehearsal_text_detail_matches_body_and_hash():
    """D4-part2 收口演练文本（春晓）同样可消费：详情与正文、哈希一致。"""
    sub = _subscribe_with_texts()
    client = sub.instances()[0]
    detail = client.get_entry("chunxiao")
    assert detail is not None
    assert detail["title"] == "春晓"
    assert detail["content"] == "春眠不觉晓，处处闻啼鸟。\n夜来风雨声，花落知多少。"
    assert (
        detail["content_hash"]
        == "sha256:" + hashlib.sha256(detail["content"].encode("utf-8")).hexdigest()
    )
    assert detail["author"] == "孟浩然"
    assert detail["license"] == "public-domain"
    assert detail["source"].startswith("《孟浩然集》")


def test_texts_library_mirror_fallback_first_endpoint_down():
    fetch_json, fetch_text = _fake_fetchers(fail_first_base=ENDPOINT_BASES[0])
    sub = subscribe(
        f"file://{LIVE_MANIFEST}", fetch_json=fetch_json, fetch_text=fetch_text
    )
    assert sub is not None
    entries = sub.instances()[0].list_entries()
    assert entries is not None
    assert {e["entry_id"] for e in entries} == {
        "jingyesi",
        "dengguangquelou",
        "chunxiao",
    }


def test_texts_library_unsigned_manifest_still_subscribes_unverified():
    """D4 加源后 manifest 签名按既有流程丢弃（维护者发布时重签）：
    无签名 manifest 仍可订阅，信任判定为 unverified，不静默当作已验证。"""
    sub = _subscribe_with_texts()
    assert sub.signature_valid is False
    assert sub.trust_decision.verdict in ("unverified", "pending")
    assert len(sub.instances()) == 1


@pytest.mark.skipif(
    not (OTT_ROOT / "spec" / "schemas" / "entry-summary.schema.json").exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过静态 profile schema 校验",
)
def test_texts_profile_passes_official_schemas():
    """本地生成的 texts/ profile 过协议仓权威 schema（与 hub CI 同源校验）。"""
    import jsonschema

    base = OTT_ROOT / "spec" / "schemas"
    summary_schema = _load_json(base / "entry-summary.schema.json")
    detail_schema = _load_json(base / "entry-detail.schema.json")
    static_schema = _load_json(base / "static-profile.schema.json")
    entries = _load_json(TEXTS_DIR / "entries.json")["entries"]
    assert len(entries) >= 1
    for entry in entries:
        jsonschema.validate(entry, summary_schema)
        detail = _load_json(TEXTS_DIR / "entries" / f"{entry['entry_id']}.json")
        jsonschema.validate(detail, detail_schema)
    jsonschema.validate(_load_json(TEXTS_DIR / "ott.json"), static_schema)
