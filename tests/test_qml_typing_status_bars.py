"""跟打页剩余状态条组件化接口测试（Phase 4-part2）。

无需 Qt 的静态接口交叉检查：AiLoadingBar / PausedBar / ZitiHintBar /
TypingTotalsBar 四个组件的声明属性，必须与 TypingPage.qml 的实例绑定
一一对应；展示组件不得直引 appBridge（接口契约：展示属性由调用方
供给，可见性与外层 Layout 由调用方控制，见 ADR-072/073）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
LAYOUT = TYPING_DIR / "TypingMainLayout.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 组件 -> {属性名: QML 类型}；AiLoadingBar / PausedBar 为纯静态条，无属性
EXPECTED_PROPS = {
    "ZitiHintBar": {"schemeText": "string", "hintText": "string"},
    "TypingTotalsBar": {"titleText": "string", "statsText": "string"},
}
STATIC_COMPONENTS = ["AiLoadingBar", "PausedBar"]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_components_and_qmldir_registration_exist():
    for name in list(EXPECTED_PROPS) + STATIC_COMPONENTS:
        assert (TYPING_DIR / f"{name}.qml").is_file(), f"missing {name}.qml"
    qmldir = _read(QMLDIR)
    for name in list(EXPECTED_PROPS) + STATIC_COMPONENTS:
        assert re.search(rf"^{name} 254\.0 {name}\.qml$", qmldir, re.M), (
            f"missing qmldir entry for {name}"
        )


def test_components_declare_expected_props():
    for name, props in EXPECTED_PROPS.items():
        source = _read(TYPING_DIR / f"{name}.qml")
        for prop, qml_type in props.items():
            assert re.search(rf"^    property {qml_type} {prop}\b", source, re.M), (
                f"{name} missing property {prop}"
            )


def test_page_instances_bind_all_props():
    # Phase 4-part41 起四条状态条迁入主布局：页面不再直持有实例，
    # 改以布局输入供给，布局内再以原属性名转给各状态条组件。
    page = _read(PAGE)
    layout = _read(LAYOUT)
    layout_inputs = {
        "ZitiHintBar": {"schemeText": "zitiSchemeText", "hintText": "zitiHintText"},
        "TypingTotalsBar": {
            "titleText": "totalsTitleText",
            "statsText": "totalsStatsText",
        },
    }
    for name, props in EXPECTED_PROPS.items():
        block = re.search(rf"{name} \{{(.*?)\n\s+\}}", layout, re.S)
        assert block, f"layout has no {name} instance"
        for prop in props:
            assert re.search(rf"\b{prop}:", block.group(1)), (
                f"layout {name} instance missing binding for {prop}"
            )
        for prop, layout_input in layout_inputs[name].items():
            assert re.search(rf"\b{layout_input}:", _page_layout_block(page)), (
                f"page layout instance missing input {layout_input} for {name}"
            )
    for name in STATIC_COMPONENTS:
        assert re.search(rf"\b{name} \{{", layout), f"layout has no {name} instance"
    assert "TypingMainLayout {" in page


def _page_layout_block(page: str) -> str:
    block = re.search(r"TypingMainLayout \{(.*?)\n    \}", page, re.S)
    return block.group(1) if block else ""


def test_components_do_not_touch_app_bridge():
    for name in list(EXPECTED_PROPS) + STATIC_COMPONENTS:
        code = "\n".join(_code_lines(_read(TYPING_DIR / f"{name}.qml")))
        assert "appBridge" not in code, f"{name} must not reference appBridge"


def test_page_has_no_leftover_inline_status_bars():
    page = _read(PAGE)
    # 内联块的静态文案 / 状态条实例必须随迁出消失；zitiHintText
    # 是 Phase 4-part41 起页面供给主布局的输入名，不再算残留，
    # 且只允许在布局实例绑定里出现一次。
    for leftover in ("AI 正在生成文本", "已暂停", "ZitiHintBar {", "TypingTotalsBar {"):
        assert leftover not in page, f"page still contains inline residue: {leftover}"
    assert page.count("zitiHintText:") == 1
    # 今日字数只允许出现一次，且必须在主布局实例的 totalsStatsText 绑定里
    assert page.count("今日字数") == 1
    assert "今日字数" in _page_totals_binding(page)


def _page_totals_binding(page: str) -> str:
    return _page_layout_block(page)
