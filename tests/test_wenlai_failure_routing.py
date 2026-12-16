"""ADR-633：晴发文失败路由分流。

登录失败此前双发：loginResult（对话框错误行）之外还发 loadFailed，
打字页/载文中心误报载文失败，且文案含 401/token 标记时误登出既有
会话；难度/分类刷新失败同样串到载文错误，设置页下拉只剩占位项；
无适配器时登录/载文/刷新静默返回，对话框转圈永久停留。
断言状态不断言文案（R5），兜底文案只断言非空。
"""

from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.application.usecases.load_wenlai_text_usecase import WenlaiLoadResult
from src.backend.models.dto.wenlai_dto import WenlaiText
from src.backend.presentation.adapters.wenlai_adapter import WenlaiAdapter
from src.backend.presentation.bridge import Bridge


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


def _build_adapter():
    gateway = MagicMock()
    gateway.is_logged_in.return_value = True
    gateway.config.base_url = "https://example.test"
    gateway.config.length = 500
    gateway.config.difficulty_level = 0
    gateway.config.category = ""
    gateway.config.segment_mode = "manual"
    gateway.config.strict_length = False
    gateway.config.display_name = ""
    gateway.config.username = "demo"
    adapter = WenlaiAdapter(gateway=gateway, load_usecase=MagicMock())
    adapter._thread_pool = _DummyThreadPool()
    return adapter, gateway


def test_login_failure_only_login_result_no_load_failed_no_logout():
    adapter, gateway = _build_adapter()
    adapter._on_text_loaded(
        WenlaiLoadResult(
            text=WenlaiText(title="当前文", content="当前正文", book_id=1, sort_num=1)
        )
    )
    gateway.login.side_effect = RuntimeError("401 token 无效")
    login_results = []
    load_failures = []
    adapter.loginResult.connect(
        lambda success, message: login_results.append((success, message))
    )
    adapter.loadFailed.connect(load_failures.append)

    adapter.login("demo", "wrong")
    adapter._thread_pool.started_workers[0].run()

    assert len(login_results) == 1
    assert login_results[0][0] is False
    assert login_results[0][1] != ""
    assert load_failures == []  # 不再误报载文失败
    gateway.logout.assert_not_called()  # 登录失败不误登出既有会话
    assert adapter.current_text is not None
    assert adapter.is_active is True


def test_difficulties_failure_routes_to_options_not_load():
    adapter, gateway = _build_adapter()
    gateway.get_difficulties.side_effect = RuntimeError("网络不可用")
    options_failures = []
    load_failures = []
    adapter.optionsLoadFailed.connect(
        lambda kind, message: options_failures.append((kind, message))
    )
    adapter.loadFailed.connect(load_failures.append)

    adapter.refreshDifficulties()
    adapter._thread_pool.started_workers[0].run()

    assert len(options_failures) == 1
    assert options_failures[0][0] == "difficulties"
    assert options_failures[0][1] != ""
    assert load_failures == []
    gateway.logout.assert_not_called()


def test_categories_auth_failure_routes_to_options_and_logs_out():
    adapter, gateway = _build_adapter()
    gateway.get_categories.side_effect = RuntimeError("登录已过期")
    options_failures = []
    load_failures = []
    adapter.optionsLoadFailed.connect(
        lambda kind, message: options_failures.append((kind, message))
    )
    adapter.loadFailed.connect(load_failures.append)

    adapter.refreshCategories()
    adapter._thread_pool.started_workers[0].run()

    assert len(options_failures) == 1
    assert options_failures[0][0] == "categories"
    assert load_failures == []
    gateway.logout.assert_called_once_with()  # 认证失效仍登出清态


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._wenlai_adapter = None
    bridge._coordinator = MagicMock()
    return bridge


def test_bridge_login_without_adapter_reports_failure():
    bridge = _build_bridge()
    received = []
    bridge.wenlaiLoginResult.connect(
        lambda success, message: received.append((success, message))
    )

    bridge.loginWenlai("demo", "secret")

    assert len(received) == 1
    assert received[0][0] is False
    assert received[0][1] != ""  # QML 据此清转圈、显对话框错误行


def test_bridge_load_without_adapter_reports_failure():
    bridge = _build_bridge()
    received = []
    bridge.wenlaiLoadFailed.connect(received.append)

    bridge.loadRandomWenlaiText()
    bridge.loadNextWenlaiSegment()
    bridge.loadPrevWenlaiSegment()

    assert len(received) == 3
    assert all(message != "" for message in received)
    # 经 _on_wenlai_load_failed 清待发成绩文本，不留悬空状态
    assert bridge._coordinator.pending_wenlai_score_text == ""


def test_bridge_refresh_options_without_adapter_reports_failure():
    bridge = _build_bridge()
    received = []
    bridge.wenlaiOptionsLoadFailed.connect(
        lambda kind, message: received.append((kind, message))
    )

    bridge.refreshWenlaiDifficulties()
    bridge.refreshWenlaiCategories()

    assert [kind for kind, _ in received] == ["difficulties", "categories"]
    assert all(message != "" for _, message in received)


def test_qml_options_error_row_and_login_empty_fallback():
    qml = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "qml"
        / "settings"
        / "WenlaiSection.qml"
    ).read_text(encoding="utf-8")
    assert 'objectName: "wenlaiOptionsErrorText"' in qml
    assert "function onWenlaiOptionsLoadFailed(kind, message)" in qml
    # 成功只清自己那路，不掩盖另一路失败
    assert 'wenlaiDifficultiesErrorText = ""' in qml
    assert 'wenlaiCategoriesErrorText = ""' in qml
    # 登录失败空文案兜底（旧直赋形态不再出现）
    assert "wenlaiLoginErrorText.text = message\n" not in qml
    # ADR-725：失败文案只认非空 string，空/异形用兜底文案。
    assert 'typeof message === "string" && message.length > 0 ? message :' in qml
