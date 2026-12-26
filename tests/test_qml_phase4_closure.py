"""Phase 4 收口门禁（Phase 4-part48）。

Phase 4（part1–part47，ADR-072–ADR-118）完成后，页面层只留状态、
实例与信号接线，布局与逻辑本体全部落在组件里；分发瘦身后发版数据
为子集字体 + 其余数据。本文件锁死收口时的规模不变量，防止页面层
悄悄回潮（布局本体写回页面、组件被误删）——语义正确性仍由各组件
的专项测试与 ui_probe 冒烟覆盖，本文件只管规模与清单：

- 页面行数预算：各页面与主壳不得超过收口时的行数 + 宽松余量；
  超预算的功能性改动须先在 ADR 中说明并同步调预算，不能静默超。
- 组件清单下限：src/qml 下组件文件总数与各组件目录数量不得低于
  收口值；误删组件会先在这里暴露，而不是等到冒烟才发现。
- 组件目录均有 qmldir：目录导入的解析入口不得丢失（注册项本身
  不在此断言：部分组件经目录导入按文件名解析、或经
  Qt.createComponent 路径加载，未逐项注册是既有且有意的形态，
  见 ADR-119）。
- Phase 4 ADR 序列连续：072–118 无缺口，且本收口 ADR-119 存在。

根级具名函数清零由 tests/test_qml_pages_named_functions.py 覆盖，
冒烟覆盖度由 tests/ui_probe/test_qml_smoke.py 覆盖，发版清单由
tests/test_packaging_inventory.py 与 tests/test_packaging_fonts.py
覆盖，本文件不重复断言。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
QML_DIR = REPO_ROOT / "src/qml"
DECISIONS_DIR = REPO_ROOT / "docs/decisions"

# 收口实测行数（2026-10-31，Phase 4-part47 后）→ 预算 = 实测 + 余量。
# TextLoadHubPage 625 行是六来源状态与接线的编排规模，余量 25 行；
# 其余页面余量 10–25 行不等，Main.qml 余量 9 行。
PAGE_BUDGETS = {
    PAGES_DIR / "TextLoadHubPage.qml": 853,  # ADR-639：状态文案复制失败通知接线
    # （+6 行）+ toast 统一注释（+4 行），预算 651 → 661；仍是接线，
    # 无布局本体写回页面（H1–H4 的接线已占满原 25 行余量）；
    # ADR-725 形状守卫（直达面清洗/校验先于写状态）使页面增至
    # 853 行，预算调至当前行数 853
    PAGES_DIR / "TypingPage.qml": 491,  # ADR-451：I10 重试分发接线
    # （+18 行）+ loadErrorKind / _lastLoadSourceKey（+7 行）+ I19 阻
    # 塞 toast 接线（+1 行）+ 清错误成对化与入口记录（+8 行），预算
    # 450 → 480；仍是接线与状态，无布局本体写回页面（错误行本体在
    # TypingLoadErrorBar）；ADR-725 形状守卫增至 491 行，预算调至 491
    PAGES_DIR / "UploadTextPage.qml": 160,
    # ADR-725 形状守卫使页面增至 133 行，预算 100 → 133（当前行数）。
    PAGES_DIR / "WeakCharsPage.qml": 133,
    PAGES_DIR / "ProfilePage.qml": 60,
    PAGES_DIR
    / "SettingsPage.qml": 74,  # ADR-148：新增成绩文本区块实例化（页面仍只做实例化）
    # ADR-842：全窗口拖放导入接线（MainDropImport 实例化 + 注释
    # +6 行，本体在 shell/），预算 50 → 55（当前行数）。
    # ADR-852：全窗口粘贴导入接线（MainPasteImport 实例化 +
    # 注释 +9 行，本体在 shell/），预算 55 → 64（当前行数）。
    QML_DIR / "Main.qml": 64,
}

# 收口实测组件数（2026-10-31）→ 下限 = 实测 − 1（容忍一次有 ADR 的
# 合并删减，误删一批会在此暴露）。
DIR_MINIMUMS = {
    "hub": 16,
    "typing": 34,
    "settings": 7,
    "profile": 4,
    "weakchars": 4,
    "upload": 7,
    "shell": 2,
    "components": 9,
}
TOTAL_QML_MINIMUM = 90


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def test_page_line_budgets() -> None:
    """页面行数不得超过预算：布局本体写回页面会先超预算。"""
    over = []
    for path, budget in PAGE_BUDGETS.items():
        assert path.exists(), f"页面文件丢失: {path}"
        count = _line_count(path)
        if count > budget:
            over.append(f"{path.name}: {count} 行 > 预算 {budget} 行")
    assert not over, (
        "页面行数超预算（布局本体可能写回页面，须先在 ADR 中说明并调预算）:\n"
        + "\n".join(over)
    )


def test_component_inventory_minimums() -> None:
    """组件清单下限：总数与各目录数量不得低于收口值。"""
    total = len(list(QML_DIR.rglob("*.qml")))
    assert total >= TOTAL_QML_MINIMUM, (
        f"src/qml 下 QML 文件仅 {total} 个，低于收口下限 {TOTAL_QML_MINIMUM} 个"
    )
    short = []
    for dirname, minimum in DIR_MINIMUMS.items():
        count = len(list((QML_DIR / dirname).glob("*.qml")))
        if count < minimum:
            short.append(f"{dirname}: {count} 个 < 下限 {minimum} 个")
    assert not short, "组件目录数量低于收口下限:\n" + "\n".join(short)


def test_component_dirs_have_qmldir() -> None:
    """每个组件目录都有 qmldir（目录导入的解析入口不得丢失）。"""
    missing = [
        dirname
        for dirname in DIR_MINIMUMS
        if not (QML_DIR / dirname / "qmldir").exists()
    ]
    assert not missing, f"以下组件目录缺 qmldir: {missing}"


def test_phase4_adr_series_continuous() -> None:
    """Phase 4 ADR 序列 072–118 连续无缺口，且收口 ADR-119 存在。"""
    import re

    numbers = set()
    for path in DECISIONS_DIR.glob("*.md"):
        match = re.match(r"(\d+)-", path.name)
        if match:
            numbers.add(int(match.group(1)))
    missing = [n for n in range(72, 119) if n not in numbers]
    assert not missing, f"Phase 4 ADR 序列缺号: {missing}"
    assert any(p.name.startswith("119-") for p in DECISIONS_DIR.glob("*.md")), (
        "收口 ADR-119 不存在"
    )
