"""ADR-552：两处近失适配器剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-551 轮，hidden_files/coverage_adr551_src.txt）：
- presentation/adapters/text_adapter.py 80%（205 句 / 30 缺失 / 9 未走完弧）：
  _on_text_loaded 非 str 结果（93-94 行）、requestLoadText 加载中早退
  （110 行）、当前代失败回传（173 行）、过期 finished 静默（177 行）、
  剪贴板加载中先失效（184 行）与成功 / 失败两路（189-192 行）、
  segment_no 只读属性（206 行）、get_default_source_key（220 行）、
  get_startup_source_key 兜底循环与回落（230-233 行）、
  get_default_source_label 两路（237-241 行）、refresh_runtime_config
  （282 行）、buildFileTextSession 非法入参（327 行）、
  startProviderTextSession 整方法（365-379 行）、
  buildProviderTextSession 非法入参（394 行）、
  get_text_session_segment 无会话（426 行）。
  另定向基线（本文件既有测试文件子集）显示 183-198、393-411、424-427
  行只由全量其他测试文件覆盖，本文件一并收口，使新测试自足。
- presentation/adapters/wenlai_adapter.py 86%（216 句 / 29 缺失 / 4 未走完弧）：
  logged_in（55 行）、current_user（59-60 行）、六个配置只读属性
  （88、92、96、100、104、108 行）、_finish_text_request 过期代静默
  （184->exit 弧）、_on_text_request_timeout 早退（192 行，
  定向基线；全量由其他文件覆盖）、_on_failed 非认证失败
  （198->200 弧）、过期失败非认证静默（245->247 弧）、login 整方法
  （253-258 行）与登录成功回调（263-266 行）、logout 整方法
  （270-276 行）、loadPrevSegment（291 行）、_load_adjacent 加载中
  早退（295 行）、_on_difficulties_loaded（311 行）、
  _on_categories_loaded（321 行）、updateConfig 整方法（335-343 行）。

生产代码一字未动，QML 一字未动。
"""

from __future__ import annotations

import types

import pytest
from PySide6.QtCore import QCoreApplication
from unittest.mock import MagicMock

from src.backend.application.usecases.load_text_usecase import LoadTextResult
from src.backend.application.usecases.load_wenlai_text_usecase import (
    WenlaiLoadResult,
)
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.config.text_source_config import TextSourceEntry
from src.backend.integration.segment_provider_factory import (
    SegmentProviderFactory,
)
from src.backend.models.dto.text_session import TextKind
from src.backend.models.dto.wenlai_dto import WenlaiText
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.wenlai_adapter import WenlaiAdapter


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


class DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


# ---------------------------------------------------------------- TextAdapter


def _build_text_adapter() -> tuple[TextAdapter, MagicMock, MagicMock]:
    runtime_config = MagicMock()
    runtime_config.text_source_config.default_key = "builtin_demo"
    runtime_config.text_source_config.sources = {}
    runtime_config.text_source_config.get_source.side_effect = lambda key: (
        runtime_config.text_source_config.sources.get(key)
    )
    load_text_usecase = MagicMock()
    local_text_loader = MagicMock()
    adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=load_text_usecase,
        local_text_loader=local_text_loader,
    )
    adapter._thread_pool = DummyThreadPool()
    return adapter, runtime_config, load_text_usecase


def _plan(load_text_usecase, key="local"):
    from src.backend.application.usecases.load_text_usecase import TextLoadPlan

    source_entry = TextSourceEntry(key=key, label="Local", local_path="local.txt")
    load_text_usecase.plan_load.return_value = TextLoadPlan(source_entry=source_entry)


def test_on_text_loaded_non_str_result_reports_format_error():
    """非 str 结果回格式错误，且 segment_no 在校验前已写回（93-94 行）。"""
    adapter, _, _ = _build_text_adapter()
    failures: list[str] = []
    loaded: list[tuple] = []
    adapter.textLoadFailed.connect(failures.append)
    adapter.textLoaded.connect(
        lambda text, text_id, label: loaded.append((text, text_id, label))
    )

    adapter._on_text_loaded(
        types.SimpleNamespace(
            text=123, text_id=5, source_label="剪贴板", segment_no="第1段"
        )
    )

    assert failures == ["加载文本失败：返回数据格式错误"]
    assert loaded == []
    assert adapter.segment_no == "第1段"


def test_on_text_loaded_none_text_id_maps_to_minus_one():
    """text_id 缺省回 -1，segment_no 正常写回（95 行阳性对照）。"""
    adapter, _, _ = _build_text_adapter()
    loaded: list[tuple] = []
    adapter.textLoaded.connect(
        lambda text, text_id, label: loaded.append((text, text_id, label))
    )

    adapter._on_text_loaded(
        LoadTextResult(
            success=True,
            text="正文",
            text_id=None,
            source_label="L",
            segment_no="第2段",
        )
    )

    assert loaded == [("正文", -1, "L")]
    assert adapter.segment_no == "第2段"


def test_request_load_text_while_loading_returns_early():
    """加载中再次请求不规划、不起 worker（110 行）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    adapter._text_loading = True

    adapter.requestLoadText("local")

    load_text_usecase.plan_load.assert_not_called()
    assert adapter._thread_pool.started_workers == []


def test_current_generation_worker_failure_is_reported():
    """当前代 worker 失败回传消息（173 行）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    _plan(load_text_usecase)
    failures: list[str] = []
    adapter.textLoadFailed.connect(failures.append)

    adapter.requestLoadText("local")
    worker = adapter._thread_pool.started_workers[0]
    worker.signals.failed.emit("网络中断")
    worker.signals.finished.emit()

    assert failures == ["网络中断"]
    assert adapter.text_loading is False


def test_stale_worker_failure_is_ignored_after_clear_active():
    """过期 worker 的失败回传静默丢弃（_on_text_load_failed_for_request 守卫）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    _plan(load_text_usecase)
    failures: list[str] = []
    adapter.textLoadFailed.connect(failures.append)

    adapter.requestLoadText("local")
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.clear_active()
    stale_worker.signals.failed.emit("旧请求失败")

    assert failures == []
    assert adapter.text_loading is False


def test_stale_worker_finished_is_ignored_while_new_request_loading():
    """过期 worker 的 finished 不清掉新请求的加载态（177 行）。

    只断言“什么都没发生”会留空洞：若守卫被删，_on_text_load_finished
    会把新请求的 text_loading 置 False——本测试用新请求在途断言之。
    """
    adapter, _, load_text_usecase = _build_text_adapter()
    _plan(load_text_usecase)
    states: list[bool] = []
    adapter.textLoadingChanged.connect(lambda: states.append(adapter.text_loading))

    adapter.requestLoadText("local")
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.clear_active()
    adapter.requestLoadText("local")
    assert adapter.text_loading is True
    stale_worker.signals.finished.emit()

    assert adapter.text_loading is True
    assert states == [True, False, True]


def test_load_text_from_clipboard_success_and_failure():
    """剪贴板成功回 textLoaded、失败回带原因的 textLoadFailed（189-192 行）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    loaded: list[tuple] = []
    failures: list[str] = []
    adapter.textLoaded.connect(
        lambda text, text_id, label: loaded.append((text, text_id, label))
    )
    adapter.textLoadFailed.connect(failures.append)

    load_text_usecase.load_from_clipboard.return_value = LoadTextResult(
        success=True,
        text="剪贴板内容",
        text_id=7,
        source_label="剪贴板",
        segment_no="第1段",
    )
    adapter.loadTextFromClipboard()
    assert loaded == [("剪贴板内容", 7, "剪贴板")]
    assert adapter.segment_no == "第1段"
    assert adapter.text_loading is False

    load_text_usecase.load_from_clipboard.return_value = LoadTextResult(
        success=False, text="", error_message="剪贴板为空"
    )
    adapter.loadTextFromClipboard()
    assert failures == ["加载文本失败：剪贴板为空"]
    assert adapter.text_loading is False


def test_load_text_from_clipboard_exception_is_reported():
    """剪贴板抛错经 GlobalExceptionHandler 转可读消息（193-196 行）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    failures: list[str] = []
    adapter.textLoadFailed.connect(failures.append)
    load_text_usecase.load_from_clipboard.side_effect = ValueError("剪贴板不可读")

    adapter.loadTextFromClipboard()

    assert failures == ["加载文本失败：剪贴板不可读"]
    assert adapter.text_loading is False


def test_load_text_from_clipboard_while_loading_invalidates_pending_worker():
    """加载中调剪贴板先失效旧请求：旧 worker 成功不再回传（184 行）。"""
    adapter, _, load_text_usecase = _build_text_adapter()
    _plan(load_text_usecase)
    loaded: list[tuple] = []
    adapter.textLoaded.connect(
        lambda text, text_id, label: loaded.append((text, text_id, label))
    )
    load_text_usecase.load_from_clipboard.return_value = LoadTextResult(
        success=True,
        text="剪贴板内容",
        text_id=9,
        source_label="剪贴板",
        segment_no="第3段",
    )

    adapter.requestLoadText("local")
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.loadTextFromClipboard()
    stale_worker.signals.succeeded.emit(
        LoadTextResult(success=True, text="旧文本", text_id=1, source_label="旧")
    )

    assert loaded == [("剪贴板内容", 9, "剪贴板")]
    assert adapter.segment_no == "第3段"


def test_segment_no_property_defaults_to_empty():
    """segment_no 缺省为空串（206 行）。"""
    adapter, _, _ = _build_text_adapter()
    assert adapter.segment_no == ""


def test_get_default_source_key():
    """get_default_source_key 直返配置默认 key（220 行）。"""
    adapter, runtime_config, _ = _build_text_adapter()
    runtime_config.text_source_config.default_key = "local_b"
    assert adapter.get_default_source_key() == "local_b"


def test_get_startup_source_key_falls_back_to_first_source_when_default_missing():
    """默认 key 不在来源表时兜底循环回首个来源（230-232 行）。

    v2 下 is_local 恒 True，循环首个即中；断言返回值确为首个来源的 key。
    """
    adapter, runtime_config, _ = _build_text_adapter()
    runtime_config.text_source_config.default_key = "missing"
    runtime_config.text_source_config.sources = {
        "a": TextSourceEntry(key="a", label="A", local_path="a.txt"),
        "b": TextSourceEntry(key="b", label="B", local_path="b.txt"),
    }
    assert adapter.get_startup_source_key() == "a"


def test_get_startup_source_key_skips_non_local_source():
    """兜底循环跳过非本地来源、取首个本地来源（231->230 弧）。

    v2 下 TextSourceEntry.is_local 恒 True，该弧生产上不可达；此处用
    is_local=False 的桩来源锁定“跳过非本地来源”的循环语义。
    """
    adapter, runtime_config, _ = _build_text_adapter()
    runtime_config.text_source_config.default_key = "missing"
    runtime_config.text_source_config.sources = {
        "remote": types.SimpleNamespace(key="remote", label="远端", is_local=False),
        "b": TextSourceEntry(key="b", label="B", local_path="b.txt"),
    }
    assert adapter.get_startup_source_key() == "b"


def test_get_startup_source_key_falls_back_to_default_when_no_sources():
    """默认 key 缺失且来源表为空时回落默认 key（233 行）。"""
    adapter, runtime_config, _ = _build_text_adapter()
    runtime_config.text_source_config.default_key = "missing"
    runtime_config.text_source_config.sources = {}
    assert adapter.get_startup_source_key() == "missing"


def test_get_default_source_label_found_and_missing():
    """默认来源 label：找到回 label、找不到回空串（237-241 行）。"""
    adapter, runtime_config, _ = _build_text_adapter()
    runtime_config.text_source_config.default_key = "builtin_demo"
    runtime_config.text_source_config.sources = {
        "builtin_demo": TextSourceEntry(
            key="builtin_demo", label="本地示例", local_path="demo.txt"
        ),
    }
    assert adapter.get_default_source_label() == "本地示例"

    runtime_config.text_source_config.default_key = "missing"
    assert adapter.get_default_source_label() == ""


def test_refresh_runtime_config_reloads():
    """refresh_runtime_config 转调配置 reload（282 行）。"""
    adapter, runtime_config, _ = _build_text_adapter()
    adapter.refresh_runtime_config()
    runtime_config.reload.assert_called_once_with()


@pytest.mark.parametrize(
    "file_path,slice_size",
    [("", 2), ("/x.txt", 0), ("/x.txt", -1)],
)
def test_build_file_text_session_invalid_args_return_none(
    tmp_path, file_path, slice_size
):
    """空路径或非正片长直接回 None（327 行）。

    用真实工厂：若守卫被删，create_file 会对非法入参抛错而非回 None，
    探针 T15 靠此区分。
    """
    adapter, _ = _build_real_text_adapter(tmp_path)
    assert (
        adapter.buildFileTextSession(
            file_path=file_path,
            kind=TextKind.LOCAL_ARTICLE,
            identifier="a1",
            title="示例",
            version="v1",
            slice_size=slice_size,
        )
        is None
    )


def _build_real_text_adapter(tmp_path):
    runtime_config = RuntimeConfig()
    adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=MagicMock(),
        local_text_loader=MagicMock(),
        segment_provider_factory=SegmentProviderFactory(),
    )
    adapter._thread_pool = DummyThreadPool()
    p = tmp_path / "sample.txt"
    p.write_text("你好世界", encoding="utf-8")
    return adapter, str(p)


def test_start_provider_text_session_attaches_and_returns_first_segment(
    tmp_path,
):
    """startProviderTextSession 建会话、挂为当前会话、回首段（365-379 行）。"""
    adapter, path = _build_real_text_adapter(tmp_path)
    provider = SegmentProviderFactory().create_file(path)

    result = adapter.startProviderTextSession(
        provider=provider,
        kind=TextKind.LOCAL_ARTICLE,
        identifier="p1",
        title="示例",
        version="v1",
        slice_size=2,
        source_key="local",
    )

    assert result is not None
    assert result.content == "你好"
    assert result.index == 1
    assert result.total == 2
    assert adapter.text_session_usecase is not None
    assert adapter.get_text_session_segment(2).content == "世界"


@pytest.mark.parametrize(
    "provider,slice_size",
    [(None, 2), ("placeholder", 0)],
)
def test_start_provider_text_session_invalid_args_return_none(
    tmp_path, provider, slice_size
):
    """provider 为 None 或片长非正时回 None（365-379、394 行）。"""
    adapter, path = _build_real_text_adapter(tmp_path)
    real_provider = SegmentProviderFactory().create_file(path) if provider else None
    assert (
        adapter.startProviderTextSession(
            provider=real_provider,
            kind=TextKind.LOCAL_ARTICLE,
            identifier="p1",
            title="示例",
            version="v1",
            slice_size=slice_size,
        )
        is None
    )
    assert adapter.text_session_usecase is None


def test_build_provider_text_session_does_not_replace_active_session(tmp_path):
    """buildProviderTextSession 只构建不替换当前会话（393-411 行）。"""
    adapter, path = _build_real_text_adapter(tmp_path)
    adapter._text_session_usecase = sentinel = object()
    provider = SegmentProviderFactory().create_file(path)

    built = adapter.buildProviderTextSession(
        provider=provider,
        kind=TextKind.LOCAL_ARTICLE,
        identifier="p1",
        title="示例",
        version="v1",
        slice_size=2,
        source_key="local",
    )

    assert built is not None
    usecase, result = built
    assert result.content == "你好"
    assert usecase.handle.source_key == "local"
    assert adapter.text_session_usecase is sentinel


def test_get_text_session_segment_without_session_returns_none():
    """无当前会话时取段回 None（424-427 行、426 行）。"""
    adapter, _, _ = _build_text_adapter()
    assert adapter.text_session_usecase is None
    assert adapter.get_text_session_segment(1) is None


# ---------------------------------------------------------------- WenlaiAdapter


def _build_wenlai_adapter() -> tuple[WenlaiAdapter, MagicMock, MagicMock]:
    gateway = MagicMock()
    gateway.is_logged_in.return_value = False
    gateway.config.base_url = "https://example.test"
    gateway.config.length = 500
    gateway.config.difficulty_level = 0
    gateway.config.category = ""
    gateway.config.segment_mode = "manual"
    gateway.config.strict_length = False
    gateway.config.display_name = ""
    gateway.config.username = ""
    usecase = MagicMock()
    adapter = WenlaiAdapter(gateway=gateway, load_usecase=usecase)
    adapter._thread_pool = DummyThreadPool()
    return adapter, gateway, usecase


def _wenlai_result(title="书", content="正文"):
    return WenlaiLoadResult(
        text=WenlaiText(title=title, content=content, book_id=1, sort_num=1)
    )


def test_logged_in_property():
    """logged_in 直返网关登录态（55 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    assert adapter.logged_in is False
    gateway.is_logged_in.return_value = True
    assert adapter.logged_in is True


def test_current_user_prefers_display_name_then_username():
    """current_user 优先 display_name、缺省回 username（59-60 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    gateway.config.display_name = "小明"
    gateway.config.username = "wenlai_user"
    assert adapter.current_user == "小明"
    gateway.config.display_name = ""
    assert adapter.current_user == "wenlai_user"


def test_config_readonly_properties():
    """六个配置只读属性直返网关配置（88、92、96、100、104、108 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    assert adapter.base_url == "https://example.test"
    assert adapter.length == 500
    assert adapter.difficulty_level == 0
    assert adapter.category == ""
    assert adapter.segment_mode == "manual"
    assert adapter.strict_length is False
    gateway.config.length = 777
    gateway.config.difficulty_level = 3
    gateway.config.category = "古贤"
    gateway.config.segment_mode = "auto"
    gateway.config.strict_length = True
    assert adapter.length == 777
    assert adapter.difficulty_level == 3
    assert adapter.category == "古贤"
    assert adapter.segment_mode == "auto"
    assert adapter.strict_length is True


def test_finish_text_request_with_stale_generation_is_noop():
    """过期代的 finish 不清加载态（184->exit 弧）。"""
    adapter, _, _ = _build_wenlai_adapter()
    adapter.loadRandomText()
    assert adapter.text_loading is True

    adapter._finish_text_request(adapter._text_request_generation + 99)

    assert adapter.text_loading is True


@pytest.mark.parametrize("stale", [True, False])
def test_text_request_timeout_early_return(stale):
    """超时早退两路：过期代、或已不在加载态，均不报错（187-195 行、192 行）。

    stale=True：过期代；stale=False：当前代但 clear_active 后已不在加载态。
    """
    adapter, _, _ = _build_wenlai_adapter()
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)
    adapter.loadRandomText()
    generation = adapter._text_request_generation

    if stale:
        adapter._on_text_request_timeout(generation + 99)
        assert adapter.text_loading is True
    else:
        adapter.clear_active()
        adapter._on_text_request_timeout(generation + 1)
        assert adapter.text_loading is False

    assert failures == []


def test_auth_failure_logs_out_and_still_reports():
    """认证失败登出网关、清当前文本，仍报 loadFailed（_on_failed 认证路）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    adapter._on_text_loaded(_wenlai_result())
    failures: list[str] = []
    events: list[str] = []
    adapter.loadFailed.connect(failures.append)
    adapter.loginStateChanged.connect(lambda: events.append("login"))
    adapter.configChanged.connect(lambda: events.append("config"))

    adapter.loadRandomText()
    worker = adapter._thread_pool.started_workers[0]
    worker.signals.failed.emit("晴发文载文失败：请先在设置页登录晴发文")

    gateway.logout.assert_called_once_with()
    assert adapter.current_text is None
    assert adapter.is_active is False
    assert failures == ["晴发文载文失败：请先在设置页登录晴发文"]
    assert "login" in events
    assert "config" in events


def test_stale_auth_failure_still_logs_out_without_reporting():
    """过期认证失败仍登出清态，但不报 loadFailed（245-247 弧认证路）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    adapter._on_text_loaded(_wenlai_result())
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter.loadRandomText()
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.clear_active()
    stale_worker.signals.failed.emit("晴发文载文失败：登录已过期")

    gateway.logout.assert_called_once_with()
    assert adapter.current_text is None
    assert adapter.is_active is False
    assert failures == []


def test_stale_text_success_is_ignored_after_clear_active():
    """过期代的成功回传静默丢弃（_on_text_loaded_for_request 守卫）。"""
    adapter, _, _ = _build_wenlai_adapter()
    loaded: list[tuple] = []
    adapter.textLoaded.connect(lambda text, title: loaded.append((text, title)))

    adapter.loadRandomText()
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.clear_active()
    stale_worker.signals.succeeded.emit(_wenlai_result("旧文", "旧正文"))

    assert loaded == []
    assert adapter.current_text is None
    assert adapter.is_active is False


def test_text_request_timeout_proceeds_for_current_loading_request():
    """当前代且在加载态的超时清加载态并报错（187-195 行进行路）。"""
    adapter, _, _ = _build_wenlai_adapter()
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter.loadRandomText()
    adapter._on_text_request_timeout(adapter._text_request_generation)

    assert failures == ["晴发文请求超时，请稍后重试"]
    assert adapter.text_loading is False


def test_next_segment_requires_current_wenlai_text():
    """无当前文本时换段直接报“请先加载晴发文文本”（296-298 行）。"""
    adapter, _, _ = _build_wenlai_adapter()
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter.loadNextSegment()

    assert failures == ["请先加载晴发文文本"]
    assert adapter._thread_pool.started_workers == []


def test_non_auth_failure_is_reported_without_logout():
    """非认证失败只报 loadFailed，不登出、不清当前文本（198->200 弧）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    adapter._on_text_loaded(_wenlai_result())
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter.loadRandomText()
    worker = adapter._thread_pool.started_workers[0]
    worker.signals.failed.emit("晴发文载文失败：网络错误")

    assert failures == ["晴发文载文失败：网络错误"]
    gateway.logout.assert_not_called()
    assert adapter.current_text is not None
    assert adapter.is_active is True


def test_stale_non_auth_failure_is_silent():
    """过期失败且非认证时静默丢弃：不报错、不登出（245->247 弧）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter.loadRandomText()
    stale_worker = adapter._thread_pool.started_workers[0]
    adapter.clear_active()
    stale_worker.signals.failed.emit("晴发文载文失败：网络错误")

    assert failures == []
    gateway.logout.assert_not_called()


def test_login_success_emits_result_and_refreshes_lists():
    """登录成功回 loginResult、发登录态信号并刷新难度与分类（253-258、263-266 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    results: list[tuple] = []
    events: list[str] = []
    adapter.loginResult.connect(lambda ok, msg: results.append((ok, msg)))
    adapter.loginStateChanged.connect(lambda: events.append("login"))

    adapter.login("u", "p")
    login_worker = adapter._thread_pool.started_workers[0]
    login_worker.run()

    gateway.login.assert_called_once_with("u", "p")
    assert results == [(True, "晴发文登录成功")]
    assert events == ["login"]
    assert len(adapter._thread_pool.started_workers) == 3
    assert adapter.loading is True  # 两个刷新 worker 在途

    difficulties: list[list] = []
    categories: list[list] = []
    adapter.difficultiesLoaded.connect(difficulties.append)
    adapter.categoriesLoaded.connect(categories.append)
    adapter._thread_pool.started_workers[1].signals.succeeded.emit(
        [types.SimpleNamespace(id=1, name="简单", count=5)]
    )
    adapter._thread_pool.started_workers[2].signals.succeeded.emit(
        [types.SimpleNamespace(code="gx", name="古贤")]
    )
    assert difficulties == [[{"id": 1, "name": "简单", "count": 5}]]
    assert categories == [[{"code": "gx", "name": "古贤"}]]
    adapter._thread_pool.started_workers[1].signals.finished.emit()
    adapter._thread_pool.started_workers[2].signals.finished.emit()
    assert adapter.loading is False


def test_login_failure_reports_result():
    """登录失败回 loginResult(False, 消息)（259-260 行 lambda）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    results: list[tuple] = []
    adapter.loginResult.connect(lambda ok, msg: results.append((ok, msg)))

    adapter.login("u", "p")
    worker = adapter._thread_pool.started_workers[0]
    worker.signals.failed.emit("密码错误")

    assert results == [(False, "密码错误")]
    gateway.logout.assert_not_called()


def test_logout_clears_state_and_emits_signals():
    """logout 登出网关、清当前文本与激活态、发两信号（270-276 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    adapter._on_text_loaded(_wenlai_result())
    events: list[str] = []
    adapter.configChanged.connect(lambda: events.append("config"))
    adapter.loginStateChanged.connect(lambda: events.append("login"))

    adapter.logout()

    gateway.logout.assert_called_once_with()
    assert adapter.current_text is None
    assert adapter.is_active is False
    assert events == ["config", "login"]


def test_load_prev_segment_uses_adjacent_usecase():
    """loadPrevSegment 经 _load_adjacent 调 prev 段（291 行）。"""
    adapter, _, usecase = _build_wenlai_adapter()
    usecase.load_adjacent.return_value = _wenlai_result("下一段", "下一段正文")
    adapter._on_text_loaded(_wenlai_result())
    current = adapter.current_text
    loaded: list[tuple] = []
    adapter.textLoaded.connect(lambda text, title: loaded.append((text, title)))

    adapter.loadPrevSegment()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    usecase.load_adjacent.assert_called_once_with(current, "prev")
    assert loaded == [("下一段正文", "下一段")]


def test_load_adjacent_while_loading_returns_early():
    """换段请求在加载中时直接丢弃、不起 worker、不报错（295 行）。

    只断言“不起 worker”会留空洞：_run_text_worker 自己也有加载中守卫，
    删掉 _load_adjacent 的守卫后有文本时仍不起 worker；无文本时才可区分——
    守卫在时静默丢弃，删掉后会误报“请先加载晴发文文本”。
    """
    adapter, _, _ = _build_wenlai_adapter()
    failures: list[str] = []
    adapter.loadFailed.connect(failures.append)

    adapter._on_text_loaded(_wenlai_result())
    adapter._text_loading = True
    adapter.loadNextSegment()
    assert adapter._thread_pool.started_workers == []

    adapter._current_text = None
    adapter.loadNextSegment()
    assert adapter._thread_pool.started_workers == []
    assert failures == []


def test_update_config_forwards_kwargs_and_emits():
    """updateConfig 原样转调网关并发 configChanged（335-343 行）。"""
    adapter, gateway, _ = _build_wenlai_adapter()
    events: list[str] = []
    adapter.configChanged.connect(lambda: events.append("config"))

    adapter.updateConfig("https://wenlai.test", 800, 2, "古贤", "auto", True)

    gateway.update_config.assert_called_once_with(
        base_url="https://wenlai.test",
        length=800,
        difficulty_level=2,
        category="古贤",
        segment_mode="auto",
        strict_length=True,
    )
    assert events == ["config"]


def test_clear_active_on_fresh_adapter_emits_nothing():
    """无当前文本且未激活时 clear_active 直接返回、不发信号（77-84 行阳性对照）。"""
    adapter, _, _ = _build_wenlai_adapter()
    events: list[str] = []
    adapter.configChanged.connect(lambda: events.append("config"))

    adapter.clear_active()

    assert events == []
    assert adapter.current_text is None
    assert adapter.is_active is False
