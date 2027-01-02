"""OTT Source Hub manifest 跨仓集成测试。

验证 hub 仓库（ott-source-hub）的 manifest 可被 typetype 完整解析：
1. 通过协议仓 spec/schemas/ott-repo.schema.json 权威校验
2. 联邦层按四种源类型（instance/rule/bridge/script）构建客户端
3. L1/L1.5/L2 源条目可聚合；L3 在 trust=verified 时执行

hub manifest 由 CI 的 manifest-validate.yml 保证与协议仓 schema 同步；
本测试防止客户端侧解析漂移。
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import jsonschema
import pytest

from src.backend.config.runtime_config import (
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
)
from src.backend.integration.ott_federation_provider import (
    _BridgeClient,
    OttFederationProvider,
)
from src.backend.integration.ott_normalization import (
    _bridge_authority,
    _script_authority,
)
from src.backend.integration.ott_repo_manifest import (
    RepoManifestCache,
    validate_repo_manifest,
)

HUB_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "hub" / "ott-repo.json"

# 兄弟仓（与 test_ott_repo_manifest.py 同款解析，见 ADR-186）：
# 协议仓规范拆分后官方 schema 在 spec/schemas/，旧 schemas/ 路径已失效，
# 曾让本文件的权威校验静默跳过；兄弟仓在场却找不到 schema 时显式失败。
OTT_REPO_ROOT = Path(__file__).resolve().parents[2] / "open-typing-texts"
LIVE_HUB_MANIFEST = (
    Path(__file__).resolve().parents[2] / "ott-source-hub" / "ott-repo.json"
)


def _resolve_official_schema_path() -> Path | None:
    candidates = [
        OTT_REPO_ROOT / "spec" / "schemas" / "ott-repo.schema.json",
        OTT_REPO_ROOT / "schemas" / "ott-repo.schema.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    if not OTT_REPO_ROOT.exists():
        return None
    matches = sorted(
        p for p in OTT_REPO_ROOT.rglob("ott-repo.schema.json") if ".git" not in p.parts
    )
    return matches[0] if matches else None


pytestmark = pytest.mark.skipif(
    not HUB_FIXTURE.exists(),
    reason="hub manifest fixture 缺失（tests/fixtures/hub/ott-repo.json）",
)


def _load_hub_manifest() -> dict:
    return json.loads(HUB_FIXTURE.read_text(encoding="utf-8"))


def _mock_http(json_data):
    client = MagicMock(spec=httpx.Client)
    text = json.dumps(json_data)
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = text
    response.headers = {"content-length": str(len(text))}
    response.raise_for_status = MagicMock()
    response.json.return_value = json_data
    response.content = json.dumps(json_data).encode(
        "utf-8"
    )  # ADR-661: 生产改读 content
    client.get.return_value = response
    client.post.return_value = response
    return client


def _federation_with_hub(
    tmp_path, trust_state="verified", script_data=None, manifest=None
):
    """创建一个订阅 hub 的 OttFederationProvider（manifest 预写缓存跳过网络）。"""
    config = MagicMock(spec=RuntimeConfig)
    config.ott = OttConfig(cache_ttl_seconds=3600, max_content_bytes=1_048_576)
    repo_entry = SourceRepoEntry(
        url="https://raw.githubusercontent.com/whynusn/ott-source-hub/main/ott-repo.json",
        enabled=True,
        trust_state=trust_state,
    )
    config.source_repos = SourceReposConfig(repos=[repo_entry])

    cache_dir = tmp_path / "repo_manifest"
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_cache = RepoManifestCache(
        cache_dir=cache_dir,
        http_client=_mock_http(
            manifest if manifest is not None else _load_hub_manifest()
        ),
        async_executor=None,
    )
    provider = OttFederationProvider(
        runtime_config=config,
        manifest_cache=manifest_cache,
    )
    # 共享 http client：rule/bridge 用它；script 沙箱可注入 mock
    provider._shared_client = _mock_http(
        {
            "title": "桥接标题",
            "content": "来自桥的动态文本",
        }
    )
    return provider


def test_hub_manifest_passes_repo_schema() -> None:
    """hub manifest 必须通过 typetype 的 validate_repo_manifest（含签名/结构校验）。"""
    manifest = _load_hub_manifest()
    result = validate_repo_manifest(manifest)
    assert result is not None, "hub manifest 未通过 validate_repo_manifest"
    assert result["version"] == "1.1"
    types = {s["type"] for s in result["sources"]}
    assert types == {"ott-rule", "ott-bridge", "ott-script", "ott-instance"}


def test_official_schema_path_resolves_when_brother_repo_present() -> None:
    """兄弟仓在场时必须能解析到官方 schema：路径再漂移要报红，不是跳过。"""
    if not OTT_REPO_ROOT.exists():
        pytest.skip("open-typing-texts 兄弟仓未克隆")
    assert _resolve_official_schema_path() is not None, (
        "open-typing-texts 在兄弟目录，但找不到 ott-repo.schema.json："
        "跨仓 schema 路径已漂移，须先修复解析路径再谈跳过"
    )


def test_hub_manifest_valid_against_vendored_schema() -> None:
    """hub manifest 通过协议仓权威 schema（与 hub CI 同源校验）。"""
    if not OTT_REPO_ROOT.exists():
        pytest.skip("open-typing-texts 兄弟仓未克隆，跳过 schema 校验")
    schema_path = _resolve_official_schema_path()
    assert schema_path is not None, (
        "open-typing-texts 在兄弟目录，但找不到 ott-repo.schema.json："
        "跨仓 schema 路径已漂移，须先修复解析路径再谈跳过"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(_load_hub_manifest(), schema)


def test_live_hub_manifest_matches_vendored_fixture() -> None:
    """live hub 构建产物必须与 vendored fixture 全等：防 fixture 在 hub 重建后漂移。

    hub 侧 2026-10-24 起 adapter 包为唯一事实来源、ott-repo.json 为构建
    产物；本测试只读兄弟仓，不改 hub：live 产物与 fixture 不一致时，
    说明 fixture 已过期，须同步更新 fixture 而不是放宽断言。
    """
    if not LIVE_HUB_MANIFEST.exists():
        pytest.skip("ott-source-hub 兄弟仓未克隆，跳过 live 产物比对")
    live = json.loads(LIVE_HUB_MANIFEST.read_text(encoding="utf-8"))
    assert live == _load_hub_manifest(), (
        "live ott-source-hub/ott-repo.json 与 tests/fixtures/hub/ott-repo.json 不一致："
        "fixture 已过期，须从 live 产物同步更新 fixture"
    )
    result = validate_repo_manifest(live)
    assert result is not None, "live hub manifest 未通过 validate_repo_manifest"
    assert result["version"] == "1.1"
    types = {s["type"] for s in result["sources"]}
    assert types == {"ott-rule", "ott-bridge", "ott-script", "ott-instance"}


def test_live_hub_manifest_passes_official_schema() -> None:
    """live hub 构建产物通过协议仓权威 schema（与 hub CI schema job 同源校验）。"""
    if not LIVE_HUB_MANIFEST.exists():
        pytest.skip("ott-source-hub 兄弟仓未克隆，跳过 live 产物校验")
    if not OTT_REPO_ROOT.exists():
        pytest.skip("open-typing-texts 兄弟仓未克隆，跳过 schema 校验")
    schema_path = _resolve_official_schema_path()
    assert schema_path is not None, (
        "open-typing-texts 在兄弟目录，但找不到 ott-repo.schema.json："
        "跨仓 schema 路径已漂移，须先修复解析路径再谈跳过"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    live = json.loads(LIVE_HUB_MANIFEST.read_text(encoding="utf-8"))
    jsonschema.validate(live, schema)


def test_hub_all_sources_build_clients(tmp_path) -> None:
    """hub 的 rule（hitokoto/jisubei）+ bridge（jinrishici）+ script（zenquotes）+ instance（texts-library）全部构建客户端。"""
    provider = _federation_with_hub(tmp_path)
    clients = provider._build_clients()
    authorities = set(clients.keys())

    # L1/L1.5 rule 源
    assert "rule:io.github.whynusn.ott-source-hub:hitokoto" in authorities
    assert "rule:io.github.whynusn.ott-source-hub:jisubei" in authorities
    # L2 bridge 源
    bridge_auth = _bridge_authority("https://v1.jinrishici.com/all.json")
    assert bridge_auth in authorities
    assert isinstance(clients[bridge_auth], _BridgeClient)
    # L3 script 源（trust=verified 才构建）
    script_auth = _script_authority(
        "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/adapters/zenquotes/code/script.py"
    )
    assert script_auth in authorities
    # L1 文本库 instance 源（D4-part1：texts/ 静态 profile）
    assert "texts.ott-source-hub" in authorities


def test_hub_bridge_source_aggregates_entries(tmp_path) -> None:
    """L2 桥接源条目进入联邦聚合列表，content_mode=inline。"""
    provider = _federation_with_hub(tmp_path)
    entries = provider.list_all_entries()
    bridge_entries = [
        e
        for e in entries
        if e["_authority"] == _bridge_authority("https://v1.jinrishici.com/all.json")
    ]
    assert len(bridge_entries) >= 1
    assert bridge_entries[0]["content"] == "来自桥的动态文本"
    assert bridge_entries[0]["content_mode"] == "inline"


def test_hub_script_source_requires_verified_trust(tmp_path) -> None:
    """L3 脚本源：trust_state=verified 时构建；否则跳过（签名准入门槛）。"""
    provider_verified = _federation_with_hub(tmp_path, trust_state="verified")
    verified_clients = provider_verified._build_clients()
    script_auth = _script_authority(
        "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/adapters/zenquotes/code/script.py"
    )
    assert script_auth in verified_clients

    provider_pending = _federation_with_hub(tmp_path, trust_state="pending")
    pending_clients = provider_pending._build_clients()
    assert script_auth not in pending_clients


def test_taken_down_source_not_served_and_disputed_decorated(tmp_path) -> None:
    """D6 下架标记演练：taken-down 源不建客户端、不服务条目；
    disputed 源正常服务、条目带 _rights_status 警告标记。"""
    manifest = _load_hub_manifest()
    for src in manifest["sources"]:
        if src.get("rule_id") == "hitokoto":
            src["rights"]["status"] = "taken-down"
        if src.get("rule_id") == "jisubei":
            src["rights"]["status"] = "disputed"
    provider = _federation_with_hub(tmp_path, manifest=manifest)
    repo_id = manifest["repo_id"]
    taken = f"rule:{repo_id}:hitokoto"
    disputed = f"rule:{repo_id}:jisubei"

    assert taken not in provider.list_authorities()
    assert provider.taken_down_authorities() == {taken}
    assert provider.materialize(taken) is None
    assert provider.get_entry(taken, "whatever") is None

    assert disputed in provider.list_authorities()
    # disputed 源条目经 _decorate_with_repo_meta 带警告标记（不走网络）
    client = provider._build_clients()[disputed]
    entries = [{"entry_id": "e1", "title": "t"}]
    provider._decorate_with_repo_meta(client, disputed, entries)
    assert entries[0]["_rights_status"] == "disputed"
    assert entries[0]["_rights_license"] == "unknown"
    assert entries[0]["_rights_provenance"]


def test_list_repos_reports_taken_down_sources(tmp_path) -> None:
    """D6 后续（ADR-424）：订阅摘要带 taken_down_sources（label +
    authority），「我的订阅」据此展示已下架提示；其余源不受影响。"""
    manifest = _load_hub_manifest()
    for src in manifest["sources"]:
        if src.get("rule_id") == "hitokoto":
            src["rights"]["status"] = "taken-down"
    provider = _federation_with_hub(tmp_path, manifest=manifest)
    repo_id = manifest["repo_id"]
    taken = f"rule:{repo_id}:hitokoto"

    repos = provider.list_repos()
    assert len(repos) == 1
    assert repos[0]["taken_down_sources"] == [
        {"label": "一言（中文句子）", "authority": taken}
    ]
    # authorities 仍含已下架源（manifest 全量计数），服务集不含它。
    assert taken in repos[0]["authorities"]
    assert taken not in provider.list_authorities()
