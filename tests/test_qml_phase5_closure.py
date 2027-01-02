"""Phase 5 收口门禁（Phase 5-part11）。

Phase 5（part1–part10，ADR-120–ADR-129）完成后，薄弱字练习材料
生成子系统已端到端落地：后端链路、QML 入口、参数面板、失败路径、
参数持久化、种子控制、过期提示、材料复制、按错误率加权遍数、逐字
明细。本文件锁死收口时的规模与清单不变量，防止子系统悄悄回潮
（生成器本体写回页面、组件被误删、ADR 序列断裂）——语义正确性
仍由各轮的专项测试覆盖，本文件只管规模与清单：

- 薄弱字页面行数预算：WeakCharsPage.qml 不得超过 133 行（收口实测
  恰为 100 行，ADR-725 形状守卫增至 133 行、预算调至当前行数；
  超预算的功能性改动须先在 ADR 中说明并同步调预算，不能静默超）。
- weakchars 组件清单：目录下 6 个组件齐全且均经 qmldir 注册；src/qml
  下 QML 文件总数不得低于收口值减 1（容忍一次有 ADR 的合并删减）。
- Phase 5 ADR 序列连续：120–129 无缺口，且本收口 ADR-130 存在。
- 弱练习链路文件与专项测试文件齐全：领域服务、编排用例、Worker、
  适配器、桥接与五组专项测试缺一不可，误删会在这里暴露。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_DIR = REPO_ROOT / "src/qml"
WEAK_DIR = QML_DIR / "weakchars"
PAGE = QML_DIR / "pages" / "WeakCharsPage.qml"
DECISIONS_DIR = REPO_ROOT / "docs" / "decisions"

WEAKCHARS_COMPONENTS = {
    "WeakCharsCharCard",
    "WeakCharsReloader",
    "WeakCharsSortBar",
    "WeakCharsWeightPanel",
    "WeakPracticeGenerator",
    "WeakPracticeBreakdown",
}

# 收口实测（2026-11-01）：src/qml 下共 98 个 QML 文件，weakchars 6 个。
TOTAL_QML_MINIMUM = 97

CHAIN_FILES = [
    REPO_ROOT / "src/backend/domain/services/weak_practice_service.py",
    REPO_ROOT / "src/backend/application/usecases/generate_weak_practice_usecase.py",
    REPO_ROOT / "src/backend/workers/weak_practice_worker.py",
    REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py",
    REPO_ROOT / "src/backend/presentation/bridge.py",
]

PART_TEST_FILES = [
    REPO_ROOT / "tests/test_weak_practice_service.py",
    REPO_ROOT / "tests/test_weak_practice_chain.py",
    REPO_ROOT / "tests/test_weak_practice_params.py",
    REPO_ROOT / "tests/test_qml_weak_practice_generator.py",
    REPO_ROOT / "tests/test_qml_weak_practice_breakdown.py",
]


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def test_weakchars_page_line_budget() -> None:
    """薄弱字页面不得超过 133 行：生成器本体不得写回页面。

    ADR-725 形状守卫使页面增至 133 行，预算 100 → 133（当前行数）。
    """
    assert PAGE.exists(), "薄弱字页面文件丢失"
    count = _line_count(PAGE)
    assert count <= 133, f"WeakCharsPage.qml: {count} 行 > 预算 133 行"


def test_weakchars_component_inventory() -> None:
    """weakchars 组件齐全且均经 qmldir 注册，QML 总数不低于收口下限。"""
    present = {path.stem for path in WEAK_DIR.glob("*.qml") if path.stem != "qmldir"}
    assert WEAKCHARS_COMPONENTS <= present, (
        f"weakchars 组件缺失: {sorted(WEAKCHARS_COMPONENTS - present)}"
    )
    qmldir = (WEAK_DIR / "qmldir").read_text(encoding="utf-8")
    missing = [name for name in WEAKCHARS_COMPONENTS if f"{name} 254.0" not in qmldir]
    assert not missing, f"qmldir 缺少注册: {missing}"
    total = len(list(QML_DIR.rglob("*.qml")))
    assert total >= TOTAL_QML_MINIMUM, (
        f"src/qml 下 QML 文件仅 {total} 个，低于收口下限 {TOTAL_QML_MINIMUM} 个"
    )


def test_phase5_adr_sequence_continuous() -> None:
    """Phase 5 ADR 序列 120–129 连续，且收口 ADR-130 存在。"""
    missing = [
        number
        for number in range(120, 131)
        if not list(DECISIONS_DIR.glob(f"{number}-*.md"))
    ]
    assert not missing, f"Phase 5 ADR 序列缺口: {missing}"


def test_weak_practice_chain_and_part_tests_present() -> None:
    """弱练习链路文件与各轮专项测试文件齐全。"""
    missing_chain = [str(path) for path in CHAIN_FILES if not path.exists()]
    assert not missing_chain, f"弱练习链路文件缺失: {missing_chain}"
    missing_tests = [str(path) for path in PART_TEST_FILES if not path.exists()]
    assert not missing_tests, f"弱练习专项测试文件缺失: {missing_tests}"
