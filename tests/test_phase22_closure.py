"""Phase 22 完成宣告收口门禁（见 ADR-187）。

审计 Phase 22 的既定范围是否全部落地：Phase 22 只有 part1
（ADR-186：协议仓 open-typing-texts 2026-10-24 规范拆分后，
typetype 两处跨仓测试仍指已不存在的 schemas/ 旧路径，致 4 项
权威 schema 校验静默跳过；修复为 spec/schemas/ 优先、旧路径
兼容、全仓搜索兜底的三级解析，并补两处守卫测试与 live hub
构建产物实测）。本轮不新增任何统计口径、载体格式、合并语义
与界面组件，不改生产代码，不改另外两仓：收口门禁把 part1 的
不变量串成一条链——两处解析同指同一权威 schema 且恰为
spec/schemas/（旧路径已不存在）、fixture 与 live 产物全等且双
双通过权威 schema 与 validate_repo_manifest、权威 schema 校验
本身是“咬人的”（篡改必报红，而非 validator 那种补默认值式
宽容归一化）、两处守卫与三级兜底在源码层面齐全、ADR-187 与
ARCHITECTURE.md 同步落地。不联网、不启动 UI；兄弟仓缺席时按
旧规则跳过跨仓断言（CI 无兄弟仓时不强制失败），但守卫源码
审计项不跳过。

编号说明：Phase 22 的 ADR 是连续的——186（part1），本收口为 187。
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path

import jsonschema
import pytest

from src.backend.integration.ott_repo_manifest import validate_repo_manifest

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
FIXTURE = TESTS_DIR / "fixtures" / "hub" / "ott-repo.json"
OTT_REPO_ROOT = Path(__file__).resolve().parents[2] / "open-typing-texts"
LIVE_HUB_MANIFEST = (
    Path(__file__).resolve().parents[2] / "ott-source-hub" / "ott-repo.json"
)
EXPECTED_SCHEMA = OTT_REPO_ROOT / "spec" / "schemas" / "ott-repo.schema.json"
LEGACY_SCHEMA = OTT_REPO_ROOT / "schemas" / "ott-repo.schema.json"
ADR_187 = REPO_ROOT / "docs" / "decisions" / "187-phase22-completion-closure.md"

MANIFEST_TEST = TESTS_DIR / "test_ott_repo_manifest.py"
HUB_TEST = TESTS_DIR / "test_ott_hub_integration.py"


def _load_test_module(name: str, path: Path):
    """按文件加载一处跨仓测试模块，取其真实解析函数（不跨文件 import）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_schema() -> dict:
    return json.loads(EXPECTED_SCHEMA.read_text(encoding="utf-8"))


def _load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _load_live() -> dict:
    return json.loads(LIVE_HUB_MANIFEST.read_text(encoding="utf-8"))


@pytest.mark.skipif(
    not OTT_REPO_ROOT.exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过跨仓 schema 对齐收口",
)
def test_both_resolvers_agree_on_authoritative_schema() -> None:
    """两处解析同指同一权威 schema：两文件不得各自漂移成两份“权威”。"""
    manifest_mod = _load_test_module("phase22_closure_manifest_mod", MANIFEST_TEST)
    hub_mod = _load_test_module("phase22_closure_hub_mod", HUB_TEST)
    resolved_manifest = manifest_mod._resolve_official_schema_path()
    resolved_hub = hub_mod._resolve_official_schema_path()
    assert resolved_manifest is not None, "manifest 测试解析不到官方 schema"
    assert resolved_hub is not None, "hub 测试解析不到官方 schema"
    assert resolved_manifest == resolved_hub
    assert resolved_manifest == EXPECTED_SCHEMA


@pytest.mark.skipif(
    not OTT_REPO_ROOT.exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过跨仓 schema 对齐收口",
)
def test_authoritative_schema_is_spec_path_and_legacy_is_gone() -> None:
    """权威位置确为 spec/schemas/，且旧 schemas/ 已不存在——这正是
    part1 之前静默跳过的根因，收口时必须把“旧路径已死”写进断言，
    否则将来旧路径复活会掩盖优先级反转。"""
    assert EXPECTED_SCHEMA.exists()
    assert not LEGACY_SCHEMA.exists()
    assert not (OTT_REPO_ROOT / "schemas").exists()


@pytest.mark.skipif(
    not FIXTURE.exists(),
    reason="hub manifest fixture 缺失，跳过收口",
)
@pytest.mark.skipif(
    not OTT_REPO_ROOT.exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过跨仓 schema 对齐收口",
)
def test_fixture_passes_official_schema_and_validator() -> None:
    """vendored fixture 通过权威 schema 与 validate_repo_manifest，
    版本 1.1、源类型恰为 ott-rule / ott-bridge / ott-script / ott-instance。"""
    schema = _load_schema()
    manifest = _load_fixture()
    jsonschema.validate(manifest, schema)
    result = validate_repo_manifest(manifest)
    assert result is not None
    assert result["version"] == "1.1"
    assert {s["type"] for s in result["sources"]} == {
        "ott-rule",
        "ott-bridge",
        "ott-script",
        "ott-instance",
    }


@pytest.mark.skipif(
    not LIVE_HUB_MANIFEST.exists(),
    reason="ott-source-hub 兄弟仓未克隆，跳过 live 产物收口",
)
@pytest.mark.skipif(
    not OTT_REPO_ROOT.exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过跨仓 schema 对齐收口",
)
def test_live_equals_fixture_and_passes_official_schema() -> None:
    """live hub 构建产物与 fixture 全等，且同样通过权威 schema 与
    validator：fixture 在 hub 重建后漂移时，这一项先报红。"""
    schema = _load_schema()
    live = _load_live()
    assert live == _load_fixture(), (
        "live ott-source-hub/ott-repo.json 与 tests/fixtures/hub/ott-repo.json "
        "不一致：fixture 已过期，须从 live 产物同步更新 fixture"
    )
    jsonschema.validate(live, schema)
    result = validate_repo_manifest(live)
    assert result is not None
    assert result["version"] == "1.1"
    assert {s["type"] for s in result["sources"]} == {
        "ott-rule",
        "ott-bridge",
        "ott-script",
        "ott-instance",
    }


@pytest.mark.skipif(
    not OTT_REPO_ROOT.exists(),
    reason="open-typing-texts 兄弟仓未克隆，跳过跨仓 schema 对齐收口",
)
def test_official_schema_check_bites_on_mutation() -> None:
    """权威 schema 校验是“咬人的”：删 sources、改 version 类型、
    改源类型为非法值，三项篡改都必须报 ValidationError。

    这一点必须单列，因为 validate_repo_manifest 是宽容归一化
    （缺 sources 补 []、非法源静默丢弃）：没有 schema 这一道，
    漂移的 manifest 照样能“通过”validator。"""
    schema = _load_schema()
    base = _load_fixture()

    def _mutated(mutate) -> dict:
        manifest = copy.deepcopy(base)
        mutate(manifest)
        return manifest

    mutations = [
        lambda d: d.pop("sources"),
        lambda d: d.__setitem__("version", 123),
        lambda d: d["sources"][0].__setitem__("type", "bogus"),
    ]
    for mutate in mutations:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(_mutated(mutate), schema)


def test_both_files_carry_three_level_resolution_and_guard() -> None:
    """两处测试文件在源码层面齐全：三级解析（spec 优先 → 旧路径
    兼容 → 全仓 rglob 兜底）与“兄弟仓在场却找不到 schema 时显式
    失败”的守卫，缺一不可；本项不依赖兄弟仓，CI 无兄弟仓时也跑。"""
    for path in (MANIFEST_TEST, HUB_TEST):
        text = path.read_text(encoding="utf-8")
        assert "spec" in text and "ott-repo.schema.json" in text
        assert 'OTT_REPO_ROOT / "spec" / "schemas"' in text
        assert 'OTT_REPO_ROOT / "schemas"' in text
        assert ".rglob(" in text and '".git" not in p.parts' in text
        assert "test_official_schema_path_resolves_when_brother_repo_present" in text
        assert "路径已漂移" in text


def test_closure_docs_synced() -> None:
    """收口文档同步：ADR-187 存在且宣告 Phase 22 完成，
    ARCHITECTURE.md 已同步 Phase 22 收口（非仅 part1）。"""
    assert ADR_187.exists(), "ADR-187 缺失：收口不得只有测试没有决策记录"
    adr_text = ADR_187.read_text(encoding="utf-8")
    assert "Phase 22" in adr_text and "完成" in adr_text
    arch_text = (REPO_ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    assert "Phase 22 已收口完成" in arch_text
