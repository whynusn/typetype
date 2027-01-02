"""薄弱字页加载三态（ADR-629）。

查询走 worker 异步往返（防抖 + 线程池），此前失败只写 log、无信号
到 QML，页面只有“模型为空”一个判据：首次加载未回包时空态先亮
（把“还没查完”说成“无记录”），失败与空态同貌或静默保留旧列表。

本轮拆三态：适配器新增 weakestCharsLoadFailed（只报最新签名，
与 loaded 同口径）→ 桥接转发 → 页面 loading 转圈 / 错误行 /
空态只在成功回包且为空时出现。断言状态不断言文案（R5），
兜底文案只断言存在。
"""

import re
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
LOAD_STATUS = REPO_ROOT / "src/qml/weakchars/WeakCharsLoadStatus.qml"
QMLDIR = REPO_ROOT / "src/qml/weakchars/qmldir"
RELOADER = REPO_ROOT / "src/qml/weakchars/WeakCharsReloader.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"


def _adapter() -> CharStatsAdapter:
    adapter = CharStatsAdapter(char_stats_service=MagicMock())
    adapter._thread_pool = SyncThreadPool()  # type: ignore[attr-defined]
    return adapter


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_failed_latest_signature_emits_load_failed():
    adapter = _adapter()
    emitted: list[str] = []
    adapter.weakestCharsLoadFailed.connect(emitted.append)
    adapter._latest_requested = (10, "error_rate", None)  # type: ignore[attr-defined]
    adapter._inflight = True  # type: ignore[attr-defined]

    adapter._on_weak_chars_failed("boom", (10, "error_rate", None))  # type: ignore[attr-defined]

    assert emitted == ["boom"]
    assert adapter._inflight is False  # type: ignore[attr-defined]


def test_failed_stale_signature_stays_silent():
    """过期签名（用户已切排序）的失败不打扰当前列表，与 loaded 同口径。"""
    adapter = _adapter()
    emitted: list[str] = []
    adapter.weakestCharsLoadFailed.connect(emitted.append)
    adapter._latest_requested = (10, "error_count", None)  # type: ignore[attr-defined]
    adapter._inflight = True  # type: ignore[attr-defined]

    adapter._on_weak_chars_failed("boom", (10, "error_rate", None))  # type: ignore[attr-defined]

    assert emitted == []


def test_bridge_declares_and_forwards_load_failed():
    code = BRIDGE.read_text(encoding="utf-8")
    assert "weakestCharsLoadFailed = Signal(str)" in code
    assert "self._char_stats_adapter.weakestCharsLoadFailed.connect(" in code
    assert "self.weakestCharsLoadFailed.emit" in code


def test_reloader_announces_before_bridge_call():
    """reloadRequested 必须在桥接调用之前：无服务时同步回包清 loading。"""
    code = _code(RELOADER)
    assert "signal reloadRequested()" in code
    # ADR-725 守卫先引用 typeof bridge.loadWeakChars（非调用），
    # 故以带参调用形态定位真正的桥接调用。
    assert code.index("reloadRequested();") < code.index("bridge.loadWeakChars(10,")


def test_page_three_states_wiring():
    page = _code(PAGE)
    status = _code(LOAD_STATUS)
    # 组件注册与页面实例化（页面行数预算 100，三态本体在组件内）
    assert "WeakCharsLoadStatus 254.0 WeakCharsLoadStatus.qml" in _code(QMLDIR)
    assert "WeakCharsLoadStatus {" in page
    assert "modelCount: weakCharsModel.count" in page
    # 三态状态位在组件内
    assert "property bool loading: false" in status
    assert "property bool loadedOnce: false" in status
    assert 'property string errorMessage: ""' in status
    # 派发进入 loading 并清旧错误；页面接线一处
    assert "onReloadRequested: weakCharsLoadStatus.beginLoad()" in page
    assert "function beginLoad()" in status
    # 成功回包清 loading / 置 loadedOnce / 清错误
    assert "function onWeakestCharsLoaded(data)" in page
    assert "weakCharsLoadStatus.finishLoad();" in page
    assert "loadedOnce = true;" in status
    # 失败回包清 loading、写错误（含空文案兜底）
    assert "function onWeakestCharsLoadFailed(message)" in page
    assert "weakCharsLoadStatus.failLoad(message)" in page
    assert 'qsTr("薄弱字加载失败")' in status
    # 转圈与错误行锚点
    assert 'objectName: "weakCharsLoadingIndicator"' in status
    assert "running: root.loading" in status
    assert 'objectName: "weakCharsErrorText"' in status
    assert "visible: root.errorMessage.length > 0" in status


def test_empty_state_requires_successful_load():
    page = _code(PAGE)
    status = _code(LOAD_STATUS)
    assert "readonly property bool showEmptyState: loadedOnce" in status
    assert "errorMessage.length === 0 && modelCount === 0" in status
    assert "visible: weakCharsLoadStatus.showEmptyState" in page
    # 旧判据（模型为空即空态）不在位
    assert "visible: weakCharsModel.count === 0" not in page
