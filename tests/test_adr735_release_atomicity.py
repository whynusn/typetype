"""ADR-735：发布原子性守卫——先建 Release 再发布 OTA 清单。

探针实证（改前）：release job 步骤顺序为「生成并验证签名
version.json → 发布 version.json 到 main → 生成变更说明 →
创建 Release」。version.json 是客户端 OTA 入口
（update_checker 从 main 拉取，含 jsDelivr/ghproxy 降级链）；
若清单已推 main 而创建 Release 失败（资产上传失败、API
限流等），所有客户端会拉到指向不存在 Release 资产的新版
清单，更新下载 404，且 main 上的清单已覆盖旧版、无自动
回滚。口径：清单发布必须是 release job 的最后一步，
Release 建成后才推 main；反向失败（Release 已建、推清单
失败）只延迟 OTA 通知，重跑 workflow 即可补推（清单推送
本身幂等：diff 为空时跳过提交）。
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "build-release.yml"


def _release_step_names() -> list[str]:
    doc = yaml.safe_load(WF.read_text(encoding="utf-8"))
    return [step.get("name") for step in doc["jobs"]["release"]["steps"]]


def test_manifest_published_after_release_created() -> None:
    names = _release_step_names()
    assert names.index("创建 Release") < names.index("发布 version.json 到 main")


def test_manifest_publish_is_last_step() -> None:
    names = _release_step_names()
    assert names[-1] == "发布 version.json 到 main"


def test_manifest_generated_before_release_created() -> None:
    # version.json 本身也是 Release 资产，生成+验签必须在建
    # Release 之前，顺序链：生成 → 建 Release → 推 main。
    names = _release_step_names()
    assert names.index("生成并验证签名 version.json") < names.index("创建 Release")
