"""ADR-619：tools/ui_probe loader.py 目标测试收口。

范围：loader.py（96 句）；全量 --source=tools,scripts 实测 23%
（69 缺失 + 0 未走完弧，ADR-618 时点快照；本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定离屏装配与组件加载（LoadResult /
binding_loops / _error_dict / OffscreenHarness.__init__ / load /
close）的全部进程内可测分支。

两组测试、两种手段（探针实测，非推测）：
- 真实组：进程内构造一次真实 OffscreenHarness（RinUIWindow + mock
  bridge 全真，约 1 秒），覆盖 load() 全部路径：仓库内相对目标 /
  仓库外绝对目标、字面量 / $qml / $listmodel 三种 fixture、fixture
  解析失败（line/column 均为 0）、组件编译错误时跳过 fixture、
  required 属性缺失致 create() 返回 None、缺失文件、空 fixture 表。
  binding_loops 在真实加载时抓不到（探针实测：width/height 互绑的
  QML 加载时 MessageCollector 收不到 "Binding loop"），故该属性另用
  直接构造 LoadResult 的纯单元测试锁定。
- 替身组：__init__ 的分支依赖进程全局状态（QApplication 单例是否
  已存在、repo_root 是否已在 sys.path、环境变量是否预置），在全量
  套件里跑到的弧是不确定的（全量跑到本文件时 QGuiApplication 早已
  存在，_owns_app 恒为 False；单跑本文件时恒为 True），故两弧都用
  替身确定性覆盖：替身 QApplication / 替身 RinUIWindow 与 engine /
  替身 parse_bridge_file 与 write_mock_bridge / 替身 QQmlComponent /
  替身 tempfile。替身只覆盖 __init__/close 的分支逻辑，不碰 load()——
  load() 的全部路径由真实组覆盖。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.loader as loader_mod  # noqa: E402
from ui_probe.loader import LoadResult, OffscreenHarness  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402

_OK_QML = 'import QtQuick\nItem { property string label: "x"; width: 10; height: 10 }\n'
_VAR_QML = "import QtQuick\nItem { property var m }\n"
_BAD_QML = "import QtQuick\nItem { property string label: }\n"
_REQ_QML = "import QtQuick\nItem { required property string must }\n"


def _msg(text: str) -> CapturedMessage:
    return CapturedMessage(
        severity="warning", category="qml", message=text, file="a.qml", line=1
    )


# ---------------------------------------------------------------------------
# A 组：LoadResult / _error_dict（纯单元，无需 Qt 应用）
# ---------------------------------------------------------------------------


def test_binding_loops_filters_only_loop_messages() -> None:
    result = LoadResult(
        target="a.qml",
        ok=True,
        messages=[
            _msg("Binding loop in X"),
            _msg("plain warning"),
            _msg("Binding loop in Y"),
        ],
    )
    assert [m.message for m in result.binding_loops] == [
        "Binding loop in X",
        "Binding loop in Y",
    ]


def test_binding_loops_empty_without_messages() -> None:
    result = LoadResult(target="a.qml", ok=True)
    assert result.binding_loops == []
    assert result.load_errors == []
    assert result.messages == []
    assert result.fixtures == []


class _FakeQmlError:
    def __init__(self, message: str, line: int, column: int) -> None:
        self._message = message
        self._line = line
        self._column = column

    def description(self) -> str:
        return self._message

    def line(self) -> int:
        return self._line

    def column(self) -> int:
        return self._column


def test_error_dict_converts_error_fields() -> None:
    assert OffscreenHarness._error_dict(_FakeQmlError("boom", 3, 5)) == {
        "message": "boom",
        "line": 3,
        "column": 5,
    }


# ---------------------------------------------------------------------------
# B 组：真实 harness（模块级单例：构造一次，load 全组共用）
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def harness():
    h = OffscreenHarness(REPO_ROOT)
    yield h
    h.close()


def test_real_init_assembles_engine_and_mock_bridge(harness) -> None:
    assert harness.repo_root == REPO_ROOT.resolve()
    assert os.environ.get("QML_DISABLE_DISK_CACHE") == "1"
    assert harness.engine is not None
    assert harness._mock_bridge is not None
    assert harness._mock_component is not None
    assert harness._tmpdir is not None
    assert Path(harness._tmpdir.name).is_dir()


def test_load_ok_external_path_uses_absolute_target(harness, tmp_path) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    result = harness.load(qml)
    assert result.ok is True
    assert result.target == str(qml)
    assert result.load_errors == []
    assert result.messages == []
    assert result.fixtures == []


def test_load_ok_repo_relative_path_uses_relative_target(harness) -> None:
    qml = REPO_ROOT / "ui-probe-adr619-tmp.qml"
    qml.write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    try:
        result = harness.load(qml)
    finally:
        qml.unlink(missing_ok=True)
    assert result.ok is True
    assert result.target == "ui-probe-adr619-tmp.qml"


def test_load_missing_file_reports_component_error(harness, tmp_path) -> None:
    result = harness.load(tmp_path / "missing.qml")
    assert result.ok is False
    assert result.load_errors, "缺失文件应有组件错误"
    assert set(result.load_errors[0]) == {"message", "line", "column"}


def test_load_broken_qml_reports_line_and_column(harness, tmp_path) -> None:
    qml = tmp_path / "bad.qml"
    qml.write_text(_BAD_QML, encoding="utf-8")
    result = harness.load(qml)
    assert result.ok is False
    assert result.load_errors[0]["message"] == "Expected token `;'"
    assert result.load_errors[0]["line"] == 2
    assert result.load_errors[0]["column"] == 31


def test_load_broken_qml_skips_fixture_resolution(harness, tmp_path) -> None:
    qml = tmp_path / "bad.qml"
    qml.write_text(_BAD_QML, encoding="utf-8")
    # 组件已有错误时不解析 fixture：错误表里只有编译错误，没有“解析失败”。
    result = harness.load(qml, {"label": {"$qml": "zzz_nonexistent_xyz"}})
    assert result.ok is False
    assert len(result.load_errors) == 1
    assert "解析失败" not in result.load_errors[0]["message"]


def test_load_required_property_missing_reports_create_error(harness, tmp_path) -> None:
    qml = tmp_path / "req.qml"
    qml.write_text(_REQ_QML, encoding="utf-8")
    # 组件本身无编译错误，但 create() 返回 None：错误取自 create 后 errors()。
    result = harness.load(qml)
    assert result.ok is False
    assert (
        result.load_errors[0]["message"] == "Required property must was not initialized"
    )


def test_load_fixture_literal_injected_via_create_object(harness, tmp_path) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    before = len(harness._instances)
    result = harness.load(qml, {"label": "hello"})
    assert result.ok is True
    assert result.fixtures == ["label"]
    assert len(harness._instances) == before + 1
    assert harness._instances[-1].property("label") == "hello"


def test_load_fixture_qml_expression(harness, tmp_path) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    result = harness.load(qml, {"label": {"$qml": "'from-expr'"}})
    assert result.ok is True
    assert harness._instances[-1].property("label") == "from-expr"


def test_load_fixture_listmodel(harness, tmp_path) -> None:
    qml = tmp_path / "var.qml"
    qml.write_text(_VAR_QML, encoding="utf-8")
    result = harness.load(qml, {"m": {"$listmodel": True}})
    assert result.ok is True
    assert harness._instances[-1].property("m") is not None


def test_load_fixture_failure_is_load_error_with_zero_position(
    harness, tmp_path
) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    before = len(harness._instances)
    result = harness.load(qml, {"label": {"$qml": "zzz_nonexistent_xyz"}})
    assert result.ok is False
    assert len(harness._instances) == before, "fixture 失败时不创建实例"
    assert len(result.load_errors) == 1
    error = result.load_errors[0]
    assert "fixture 'label' 解析失败" in error["message"]
    assert error["line"] == 0
    assert error["column"] == 0


def test_load_empty_fixture_specs_uses_create(harness, tmp_path) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    result = harness.load(qml, {})
    assert result.ok is True
    assert result.fixtures == []


def test_close_clears_instances_and_tmpdir_and_is_idempotent(tmp_path) -> None:
    h = OffscreenHarness(REPO_ROOT)
    assert h._tmpdir is not None
    tmpdir_name = h._tmpdir.name
    qml = tmp_path / "ok.qml"
    qml.write_text(_OK_QML, encoding="utf-8")
    assert h.load(qml).ok is True
    assert h._instances and h._components, (
        "close 前须先有实例与组件，否则清空断言是空泛的"
    )
    h.close()
    assert h._instances == []
    assert h._components == []
    assert h._mock_component is None
    assert h._mock_bridge is None
    assert h._rin_window is None
    assert h._tmpdir is None
    assert not Path(tmpdir_name).exists()
    h.close()  # 二次 close：_tmpdir 已是 None，不重复清理


# ---------------------------------------------------------------------------
# C 组：替身 harness——__init__/close 的进程全局状态分支
# ---------------------------------------------------------------------------


class _FakeContext:
    def __init__(self) -> None:
        self.props: dict[str, object] = {}

    def setContextProperty(self, name: str, value: object) -> None:
        self.props[name] = value


class _FakeEngine:
    def __init__(self) -> None:
        self.context = _FakeContext()
        self.import_paths: list[str] = []

    def addImportPath(self, path: str) -> None:
        self.import_paths.append(path)

    def rootContext(self) -> _FakeContext:
        return self.context


class _FakeWindow:
    def __init__(self, engine: _FakeEngine) -> None:
        self.engine = engine
        self.theme_manager = object()


class _FakeApplication:
    current: object | None = None

    def __init__(self, argv) -> None:
        self.argv = list(argv)
        type(self).current = self

    @classmethod
    def instance(cls) -> object | None:
        return cls.current


def _fake_component_cls(create_result: object, errors: list | None = None):
    class _FakeComponent:
        def __init__(self, engine, url=None) -> None:
            self.engine = engine
            self.url = url

        def create(self) -> object | None:
            return create_result

        def errors(self) -> list:
            return list(errors or [])

    return _FakeComponent


class _FakeTempDir:
    def __init__(self, prefix: str | None = None) -> None:
        self.name = "/tmp/adr619-fake-tmpdir"
        self.cleaned = False

    def cleanup(self) -> None:
        self.cleaned = True


def _install_mock_harness(monkeypatch, *, engine, component_cls, platform=None):
    """替身装配：返回构造 OffscreenHarness 所需的全部替身。

    只替换 __init__ 触及的进程全局点与重量级依赖；load() 不走替身。
    """
    _FakeApplication.current = None
    monkeypatch.setattr(loader_mod, "QApplication", _FakeApplication)
    monkeypatch.setattr(loader_mod, "parse_bridge_file", lambda path: {"api": "dummy"})
    monkeypatch.setattr(
        loader_mod, "write_mock_bridge", lambda api, d: Path(d) / "mock.qml"
    )
    monkeypatch.setattr(loader_mod, "QQmlComponent", component_cls)
    font_module = ModuleType("src.backend.config.font_setup")
    font_module.setup_quick_controls_style = lambda: None
    font_module.system_fixed_font_family = lambda: "Stub Fixed"
    monkeypatch.setitem(sys.modules, "src.backend.config.font_setup", font_module)
    rinui_module = ModuleType("RinUI")
    rinui_module.RinUIWindow = lambda: _FakeWindow(engine)
    monkeypatch.setitem(sys.modules, "RinUI", rinui_module)
    tempfile_module = ModuleType("tempfile")
    tempfile_module.TemporaryDirectory = _FakeTempDir
    monkeypatch.setitem(sys.modules, "tempfile", tempfile_module)
    monkeypatch.delenv("QML_DISABLE_DISK_CACHE", raising=False)
    if platform is None:
        monkeypatch.delenv("UI_PROBE_QT_PLATFORM", raising=False)
    else:
        monkeypatch.setenv("UI_PROBE_QT_PLATFORM", platform)
    return SimpleNamespace(engine=engine)


def test_mock_init_owns_app_when_no_instance(monkeypatch) -> None:
    engine = _FakeEngine()
    bridge = object()
    _install_mock_harness(
        monkeypatch, engine=engine, component_cls=_fake_component_cls(bridge)
    )
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != str(REPO_ROOT)])
    harness = OffscreenHarness(REPO_ROOT)
    try:
        assert harness._owns_app is True
        assert isinstance(harness.app, _FakeApplication)
        assert harness.app.argv[1:] == ["-platform", "offscreen"]
        assert harness.app.argv[0] == (sys.argv[0] or "ui-probe")
        assert str(REPO_ROOT) in sys.path, "repo_root 不在 sys.path 时应自行补上"
        assert os.environ.get("QML_DISABLE_DISK_CACHE") == "1"
        assert harness.engine is engine
        assert harness._mock_bridge is bridge
        assert engine.context.props["ThemeManager"] is not None
        assert engine.context.props["qmlDebug"] is False
        # ADR-889：探针与 main.py 同口径注入系统等宽族名
        assert engine.context.props["systemFixedFontFamily"] == "Stub Fixed"
        assert engine.context.props["appBridge"] is bridge
        assert engine.context.props["resourceBaseUrl"].endswith("/resources/")
        assert str(REPO_ROOT) in engine.import_paths
    finally:
        harness.close()
    assert harness.app is None, "自有 app 时 close 应释放引用"
    assert harness._tmpdir is None


def test_mock_init_reuses_existing_app(monkeypatch) -> None:
    engine = _FakeEngine()
    bridge = object()
    _install_mock_harness(
        monkeypatch, engine=engine, component_cls=_fake_component_cls(bridge)
    )
    existing = object()
    _FakeApplication.current = existing
    harness = OffscreenHarness(REPO_ROOT)
    try:
        assert harness._owns_app is False
        assert harness.app is existing
    finally:
        harness.close()
    assert harness.app is existing, "非自有 app 时 close 不碰引用"


def test_mock_init_skips_sys_path_insert_when_present(monkeypatch) -> None:
    engine = _FakeEngine()
    _install_mock_harness(
        monkeypatch, engine=engine, component_cls=_fake_component_cls(object())
    )
    if str(REPO_ROOT) not in sys.path:
        monkeypatch.setattr(sys, "path", [str(REPO_ROOT)] + sys.path)
    before = sys.path.count(str(REPO_ROOT))
    harness = OffscreenHarness(REPO_ROOT)
    try:
        assert sys.path.count(str(REPO_ROOT)) == before
    finally:
        harness.close()


def test_mock_init_respects_preset_disk_cache_env(monkeypatch) -> None:
    engine = _FakeEngine()
    _install_mock_harness(
        monkeypatch, engine=engine, component_cls=_fake_component_cls(object())
    )
    monkeypatch.setenv("QML_DISABLE_DISK_CACHE", "0")
    harness = OffscreenHarness(REPO_ROOT)
    try:
        assert os.environ["QML_DISABLE_DISK_CACHE"] == "0"
    finally:
        harness.close()


def test_mock_init_platform_override(monkeypatch) -> None:
    engine = _FakeEngine()
    _install_mock_harness(
        monkeypatch,
        engine=engine,
        component_cls=_fake_component_cls(object()),
        platform="xcb",
    )
    harness = OffscreenHarness(REPO_ROOT)
    try:
        assert harness.app.argv[1:] == ["-platform", "xcb"]
    finally:
        harness.close()


def test_mock_init_mock_bridge_failure_raises(monkeypatch) -> None:
    engine = _FakeEngine()
    _install_mock_harness(
        monkeypatch,
        engine=engine,
        component_cls=_fake_component_cls(
            None, errors=[_FakeQmlError("mock boom", 1, 2)]
        ),
    )
    with pytest.raises(RuntimeError, match="mock bridge 加载失败"):
        OffscreenHarness(REPO_ROOT)


def test_mock_close_cleans_tmpdir_once(monkeypatch) -> None:
    engine = _FakeEngine()
    _install_mock_harness(
        monkeypatch, engine=engine, component_cls=_fake_component_cls(object())
    )
    harness = OffscreenHarness(REPO_ROOT)
    tmpdir = harness._tmpdir
    assert isinstance(tmpdir, _FakeTempDir)
    harness.close()
    assert tmpdir.cleaned is True
    assert harness._tmpdir is None
    harness.close()
    assert tmpdir.cleaned is True, "二次 close 不重复清理"
