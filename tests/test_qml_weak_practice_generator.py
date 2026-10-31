"""薄弱字练习材料生成器 QML 入口测试（Phase 5-part2）。

无需 Qt 的静态接口交叉检查：Phase 5-part1 只落地了后端链路
（ADR-120），QML 入口留待本轮。本轮新建 weakchars/
WeakPracticeGenerator.qml，WeakCharsPage 只做实例化、输入供给
与 weakPracticeGenerated 接线。

关键语义：
- 生成：取前 10 个薄弱字、每字 5 遍、每行 20 字，weighted 时传
  权重对象否则传空对象（与 WeakCharsReloader.reload() 的参数
  规则一致）；进行中置 generating、按钮禁用，重复点击不重复
  发请求；结果经 receiveMaterial(data) 落地，空材料清旧预览；
- 载入：复用既有全文载入路径，不新增后端槽——先跳跟打页
  （与载文中心“先进入打字页再载文”顺序一致），再调
  loadFullText(practiceText, "weak_practice", "薄弱字练习")；
- 页面预算：WeakCharsPage 仍在 Phase 4 收口预算 100 行内，
  且页面不定义根级具名函数、不直接调 generateWeakPractice /
  loadFullText（本体在组件内）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WEAK_DIR = REPO_ROOT / "src/qml/weakchars"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
GENERATOR = WEAK_DIR / "WeakPracticeGenerator.qml"
QMLDIR = WEAK_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert GENERATOR.is_file(), "missing WeakPracticeGenerator.qml"
    qmldir = _read(QMLDIR)
    assert "module weakchars" in qmldir
    assert re.search(
        r"^WeakPracticeGenerator 254\.0 WeakPracticeGenerator\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for WeakPracticeGenerator"


def test_generator_holds_generate_body():
    code = _code(_read(GENERATOR))
    assert "ColumnLayout {" in code
    assert "property var bridge: null" in code
    assert 'property string sortBy: "error_rate"' in code
    assert "property var sortWeights" in code
    assert "property string practiceText" in code
    assert "property bool generating" in code
    assert "property bool hasMaterial: practiceText.length > 0" in code
    assert "function generate() {" in code
    assert "if (bridge && !generating) {" in code
    assert "generating = true;" in code
    assert 'var w = sortBy === "weighted" ? sortWeights : {}' in code
    assert "bridge.generateWeakPractice(10, sortBy, w, 5, 20);" in code
    assert 'text: qsTr("生成薄弱字练习")' in code
    assert "enabled: !root.generating" in code


def test_generator_holds_receive_and_launch_body():
    code = _code(_read(GENERATOR))
    assert "function receiveMaterial(data) {" in code
    assert "generating = false;" in code
    assert 'practiceText = data.text || ""' in code
    assert "practiceChars = data.chars || []" in code
    assert "totalChars = data.totalChars || 0" in code
    assert "function startPractice() {" in code
    assert "if (bridge && practiceText.length > 0) {" in code
    assert "navigateToTyping();" in code
    assert 'bridge.loadFullText(practiceText, "weak_practice"' in code
    assert "function navigateToTyping() {" in code
    assert 'Qt.resolvedUrl("../pages/TypingPage.qml")' in code
    assert 'text: qsTr("开始练习")' in code
    assert "enabled: root.hasMaterial" in code
    assert "visible: root.hasMaterial" in code
    for forbidden in (
        "appBridge",
        "weakCharsPage",
        "weakCharsModel",
        "sortModeModel",
    ):
        assert forbidden not in code, f"generator must not reference {forbidden}"


def test_page_only_wires_generator():
    code = _code(_read(PAGE))
    assert "WeakPracticeGenerator {" in code
    assert "id: weakPracticeGenerator" in code
    assert "bridge: appBridge" in code
    assert "sortBy: weakCharsPage.sortBy" in code
    assert "sortWeights: weakCharsPage.sortWeights" in code
    assert "function onWeakPracticeGenerated(data) {" in code
    assert "weakPracticeGenerator.receiveMaterial(data)" in code
    # 本体在组件内：页面不直接调后端槽、不定义根级具名函数。
    assert "generateWeakPractice(" not in code
    assert "loadFullText(" not in code
    assert "receiveMaterial(" not in code.replace(
        "weakPracticeGenerator.receiveMaterial(data)", ""
    )
    root_functions = [
        line.strip()
        for line in code.splitlines()
        if re.match(r"^    function [A-Za-z_]", line)
    ]
    assert root_functions == [], (
        f"page still defines root-level named functions: {root_functions}"
    )


def test_page_stays_within_phase4_budget():
    count = len(_read(PAGE).splitlines())
    assert count <= 100, f"WeakCharsPage {count} 行 > 预算 100 行"
