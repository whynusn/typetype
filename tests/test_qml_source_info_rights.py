"""源详情弹窗权利信息展示接口测试（D6-part2）。

无需 Qt 的静态接口交叉检查：SourceInfoDialog 展示源级 rights
（内容许可 / 内容来源 / 权利状态），disputed 显示警告文案；
RepoEntriesPanel 组头在 disputed 时亮「权利争议」徽章；文案与配色
统一走 helpers/SourceBadges.js（单一事实源）。

数据链：manifest 归一化保留 rights → federation 经 _authority_meta
注入条目 _rights_* → OpenLibraryListModel rightsStatus 角色与
TextLoadHubPage openSourceInfo 接线 → 本弹窗。只读展示，不改
订阅/载入流程，不引入写操作。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DIALOG = REPO_ROOT / "src/qml/components/SourceInfoDialog.qml"
PANEL = REPO_ROOT / "src/qml/components/RepoEntriesPanel.qml"
BADGES = REPO_ROOT / "src/qml/helpers/SourceBadges.js"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_badges_rights_status_labels_and_colors():
    code = _code(_read(BADGES))
    assert re.search(r"function rightsStatusLabel\(status\)", code)
    assert re.search(r"function rightsStatusColor\(status, colors\)", code)
    assert re.search(r"function rightsStatusText\(status\)", code)
    # disputed → 权利争议（琥珀警告）；taken-down → 已下架（红）；
    # unmaintained → 无人维护（次要色弱化展示，继续服务、降级展示）；
    # active / 未知返回 ""（调用方据此隐藏徽章/状态行）。
    assert "权利争议" in code
    assert "已下架" in code
    assert "无人维护" in code
    assert "无人维护，内容继续提供，但可能过时" in code
    assert "systemCautionColor" in code
    assert "systemCriticalColor" in code
    assert "textSecondaryColor" in code


def test_source_info_dialog_rights_props_and_section():
    code = _code(_read(DIALOG))
    assert "property string rightsLicense" in code
    assert "property string rightsProvenance" in code
    assert "property string rightsStatus" in code
    # 权利信息区：许可 / 来源 / 状态三行，来源与状态行空时隐藏。
    assert "内容许可" in code
    assert "内容来源" in code
    assert "权利状态" in code
    assert "root.rightsLicense" in code
    assert "root.rightsProvenance" in code
    assert "Badges.rightsStatusText(root.rightsStatus)" in code
    assert "Badges.rightsStatusColor(root.rightsStatus" in code


def test_group_header_disputed_badge():
    code = _code(_read(PANEL))
    assert "model.rightsStatus" in code
    assert "Badges.rightsStatusLabel(model.rightsStatus)" in code
    assert "Badges.rightsStatusColor(model.rightsStatus" in code
    # disputed 与 unmaintained 时出现；taken-down 的源无条目、不会成组。
    assert (
        'visible: model.rightsStatus === "disputed"'
        ' || model.rightsStatus === "unmaintained"' in code
    )


def test_page_passes_rights_fields_to_source_info():
    code = _code(_read(PAGE))
    assert "entry._rights_license" in code
    assert "entry._rights_provenance" in code
    assert "entry._rights_status" in code
