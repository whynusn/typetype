"""ADR-737：OTA 清单单调发布守卫。

探针实证（改前）：build-release 并发组按 ref 分组
（``release-${{ github.ref }}``），两个 tag 的发布并行跑；
发布步骤不看 main 现清单版本直接覆盖。旧版后完成（或热修复
旧版 tag 在新版之后发布）都会把 OTA 清单降级：旧版用户被
引向旧版本，新版清单被静默覆盖。口径：全部 release 串行 +
发布前单调守卫（新 >= 现放行、现更高拒绝、现坏/缺放行即
修复、新坏拒绝）；版本比较抽到 utils 单点，客户端与发布侧
共用同一口径。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "build-release.yml"
SCRIPT = ROOT / "scripts" / "guard_manifest_publish.py"

_spec = importlib.util.spec_from_file_location("guard_manifest_publish", SCRIPT)
assert _spec is not None and _spec.loader is not None
guard = importlib.util.module_from_spec(_spec)
sys.modules["guard_manifest_publish"] = guard
_spec.loader.exec_module(guard)


def _manifest(path: Path, version: object) -> Path:
    path.write_text(json.dumps({"version": version}), encoding="utf-8")
    return path


def test_downgrade_rejected(tmp_path: Path) -> None:
    existing = _manifest(tmp_path / "old.json", "v0.5.0")
    new = _manifest(tmp_path / "new.json", "v0.4.6")
    assert guard.check(existing, new) == 1


def test_upgrade_and_equal_allowed(tmp_path: Path) -> None:
    existing = _manifest(tmp_path / "old.json", "v0.4.5")
    assert guard.check(existing, _manifest(tmp_path / "a.json", "v0.5.0")) == 0
    # 相等放行：同 tag 重跑修复资产哈希
    assert guard.check(existing, _manifest(tmp_path / "b.json", "v0.4.5")) == 0


def test_missing_or_broken_existing_allowed(tmp_path: Path) -> None:
    new = _manifest(tmp_path / "new.json", "v0.5.0")
    assert guard.check(tmp_path / "absent.json", new) == 0
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert guard.check(broken, new) == 0
    assert guard.check(_manifest(tmp_path / "nv.json", 5), new) == 0


def test_broken_new_rejected(tmp_path: Path) -> None:
    existing = _manifest(tmp_path / "old.json", "v0.4.5")
    broken = tmp_path / "broken.json"
    broken.write_text("[]", encoding="utf-8")
    assert guard.check(existing, broken) == 1
    assert guard.check(existing, tmp_path / "absent.json") == 1


def test_version_compare_single_source() -> None:
    from src.backend.integration import update_checker
    from src.backend.utils import version_compare

    assert update_checker._version_gt is version_compare.version_gt
    assert update_checker._parse_version is version_compare.parse_version
    # 与客户端同口径：预发布序、v 前缀、core 优先
    assert version_compare.version_gt("0.5.0", "0.5.0-rc1")
    assert not version_compare.version_gt("0.5.0-rc1", "0.5.0")
    assert version_compare.version_gt("v0.5.1", "0.5.0")


def test_releases_serialized() -> None:
    doc = yaml.safe_load(WF.read_text(encoding="utf-8"))
    assert doc["concurrency"] == {"group": "release", "cancel-in-progress": False}


def test_guard_runs_before_manifest_overwrite() -> None:
    doc = yaml.safe_load(WF.read_text(encoding="utf-8"))
    steps = doc["jobs"]["release"]["steps"]
    step = next(s for s in steps if s.get("name") == "发布 version.json 到 main")
    run = step["run"]
    assert "scripts/guard_manifest_publish.py" in run
    assert run.index("guard_manifest_publish.py") < run.index(
        "cp release-assets/version.json"
    )
