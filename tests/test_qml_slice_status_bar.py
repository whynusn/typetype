"""跟打页分段状态条组件化接口测试（Phase 4-part1）。

无需 Qt 的静态接口交叉检查：SliceStatusBar.qml 声明的属性/信号，
必须与 TypingPage.qml 的实例绑定一一对应；组件不得直引 appBridge
（接口契约：展示属性 + 导航信号，动作由调用方转发）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖（35 目标 0 失败，见 ADR-072）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/typing/SliceStatusBar.qml"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
QMLDIR = REPO_ROOT / "src/qml/typing/qmldir"

EXPECTED_PROPS = {
    "primaryText": "string",
    "secondaryText": "string",
    "criteriaText": "string",
    "passCount": "int",
    "sliceMode": "bool",
    "sliceIndex": "int",
    "totalSliceCount": "int",
}
EXPECTED_SIGNALS = ["prevSliceRequested", "randomSliceRequested", "nextSliceRequested"]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_component_file_and_qmldir_registration_exist():
    assert COMPONENT.is_file()
    qmldir = _read(QMLDIR)
    assert re.search(r"^SliceStatusBar 254\.0 SliceStatusBar\.qml$", qmldir, re.M)


def test_component_declares_expected_props_and_signals():
    source = _read(COMPONENT)
    for name, qml_type in EXPECTED_PROPS.items():
        assert re.search(rf"^    property {qml_type} {name}\b", source, re.M), (
            f"missing property {name}"
        )
    for name in EXPECTED_SIGNALS:
        assert re.search(rf"^    signal {name}\b", source, re.M), (
            f"missing signal {name}"
        )


def test_component_does_not_touch_app_bridge():
    # 组件只负责展示与发信号；appBridge 由调用方持有（见 ADR-072）。
    # 注释行不算代码引用，先剔除再断言。
    code_lines = [
        line
        for line in _read(COMPONENT).splitlines()
        if not line.strip().startswith("//")
    ]
    assert "appBridge" not in "\n".join(code_lines)


def test_page_binds_every_prop_and_signal():
    page = _read(PAGE)
    block = re.search(r"SliceStatusBar \{(.*?)\n                    \}", page, re.S)
    assert block is not None, "TypingPage 缺少 SliceStatusBar 实例"
    instance = block.group(1)
    assert "id: sliceStatusBar" in instance
    for name in EXPECTED_PROPS:
        assert re.search(rf"^\s*{name}:", instance, re.M), f"page 未绑定 {name}"
    for name in EXPECTED_SIGNALS:
        handler = "on" + name[0].upper() + name[1:]
        assert handler in instance, f"page 未处理 {handler}"


def test_page_signal_handlers_forward_to_app_bridge():
    page = _read(PAGE)
    assert "onPrevSliceRequested" in page and "loadPrevSlice" in page
    assert "onRandomSliceRequested" in page and "loadRandomSlice" in page
    assert "onNextSliceRequested" in page and "loadNextSlice" in page


def test_no_inline_slice_status_block_left_in_page():
    page = _read(PAGE)
    # 旧内联块的特征：页内直接出现“达标次数”拼接与分段兜底文案。
    assert "分段模式下的成绩仅本地记录" not in page
    assert page.count("id: sliceStatusBar") == 1
