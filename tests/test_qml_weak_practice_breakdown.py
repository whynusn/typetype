"""薄弱字练习材料逐字明细测试（Phase 5-part10）。

无需 Qt 的静态接口交叉检查：后端材料自带的 counts / errorRates
经 Worker -> Adapter -> Bridge 的 dict 信号原样透传到 QML（part1
链路已验证 dict 直通，本轮不新增后端槽），生成器落地时同步存
practiceCounts / practiceErrorRates，明细拼串与排序本体整体落
新 weakchars/WeakPracticeBreakdown.qml 组件。

关键语义：
- 明细按错误率降序排（并列按码点升序），每项为
  “字 错误率%×遍数遍”，项间以“ · ”分隔；
- 缺失键按 0 兜底（后端缺失该字错误率时不丢项、不崩）；
- 无字时组件整体不可见，不占行高、不出空标题；
- 空材料清零 counts / errorRates，不残留上一轮明细；
- 页面零改动、仍在预算内（ADR-725 形状守卫后 133 行），weakchars
  组件经 qmldir 注册。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WEAK_DIR = REPO_ROOT / "src/qml/weakchars"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
GENERATOR = WEAK_DIR / "WeakPracticeGenerator.qml"
BREAKDOWN = WEAK_DIR / "WeakPracticeBreakdown.qml"
QMLDIR = WEAK_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_breakdown_component_and_qmldir_registration_exist():
    assert BREAKDOWN.is_file(), "missing WeakPracticeBreakdown.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^WeakPracticeBreakdown 254\.0 WeakPracticeBreakdown\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for WeakPracticeBreakdown"


def test_breakdown_sorts_by_error_rate_and_formats_items():
    code = _code(_read(BREAKDOWN))
    assert "ColumnLayout {" in code
    assert "visible: chars.length > 0" in code
    assert "property var chars: []" in code
    assert "property var counts: ({})" in code
    assert "property var errorRates: ({})" in code
    assert "function breakdownText() {" in code
    # 错误率降序、并列码点升序；缺失键按 0 兜底。
    assert "chars.slice().sort(function (a, b) {" in code
    assert "return rb - ra;" in code
    assert "errorRates[a] !== undefined ? errorRates[a] : 0" in code
    assert "counts[ch] !== undefined ? counts[ch] : 0" in code
    assert 'return ch + " " + Math.round(rate) + "%×" + count + "遍";' in code
    assert '.join(" · ")' in code
    assert "text: root.breakdownText()" in code
    assert "wrapMode: Text.Wrap" in code
    # W6（ADR-454 已删）：「逐字明细」小标题去掉，明细行格式 + 位置自明。
    assert 'qsTr("逐字明细")' not in code
    # 明细本体在组件内：不引用页面与桥接，不直接调后端槽。
    for forbidden in ("appBridge", "weakCharsPage", "generateWeakPractice"):
        assert forbidden not in code, f"breakdown must not reference {forbidden}"


def test_generator_stores_counts_and_rates_and_wires_breakdown():
    code = _code(_read(GENERATOR))
    assert "property var practiceCounts: ({})" in code
    assert "property var practiceErrorRates: ({})" in code
    assert "practiceCounts = data.counts || {};" in code
    assert "practiceErrorRates = data.errorRates || {};" in code
    # 空材料（无数据分支）清零明细，不残留上一轮。
    empty_body = code.split("if (!data) {")[1].split("return;", 1)[0]
    assert "practiceCounts = {};" in empty_body
    assert "practiceErrorRates = {};" in empty_body
    # 生成器只做实例化与输入供给，明细拼串本体不在生成器内。
    assert "WeakPracticeBreakdown {" in code
    assert "chars: root.practiceChars" in code
    assert "counts: root.practiceCounts" in code
    assert "errorRates: root.practiceErrorRates" in code
    assert "breakdownText()" not in code
    # 页面零改动：不持有明细属性与组件调用，仍在预算内。
    page_code = _code(_read(PAGE))
    for token in (
        "practiceCounts",
        "practiceErrorRates",
        "WeakPracticeBreakdown",
        "breakdownText",
    ):
        assert token not in page_code, "明细状态只属于生成器组件，不上浮到页面"
    # ADR-725 形状守卫使页面增至 133 行，预算调至当前行数。
    assert len(_read(PAGE).splitlines()) <= 133
