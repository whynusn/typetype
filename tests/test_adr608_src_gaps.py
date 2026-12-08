"""ADR-608: ziti_adapter.py 剩余单点盲区目标测试收口。

缺口来源：ADR-607 轮全量覆盖报告（src/backend/presentation/adapters/ziti_adapter.py
85%，77 句 / 10 缺失 / 2 未走完弧）：50、56-58、85-91、96、103。
夹具沿用既有 test_ziti_adapter.py 的 DummyThreadPool 形态（worker 同步 run），
gateway 一律用 MagicMock，不碰真实仓库与文件。
"""

from unittest.mock import MagicMock

from src.backend.models.dto.ziti import ZitiScheme, ZitiSchemeData
from src.backend.presentation.adapters.ziti_adapter import ZitiAdapter


class DummyThreadPool:
    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


def _build_adapter() -> tuple[ZitiAdapter, MagicMock, DummyThreadPool]:
    gateway = MagicMock()
    adapter = ZitiAdapter(gateway=gateway)
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, gateway, pool


def _scheme_data() -> ZitiSchemeData:
    return ZitiSchemeData(
        scheme=ZitiScheme(name="小鹤", entry_count=2),
        hints={"一": "yi", "二": "er"},
    )


# A _import_scheme 直通（50 行）
def test_adr608_import_scheme_passthrough_returns_gateway_name() -> None:
    adapter, gateway, _ = _build_adapter()
    gateway.import_scheme.return_value = "小鹤"

    assert adapter._import_scheme("/tmp/a.txt") == "小鹤"

    gateway.import_scheme.assert_called_once_with("/tmp/a.txt")


# B _on_scheme_imported（56-58 行）：发信号 + 连锁重载两路
def test_adr608_on_scheme_imported_emits_and_reloads_both() -> None:
    adapter, gateway, pool = _build_adapter()
    gateway.list_schemes.return_value = [ZitiScheme(name="小鹤", entry_count=2)]
    gateway.load_scheme.return_value = _scheme_data()
    imported: list[str] = []
    adapter.schemeImported.connect(imported.append)
    loaded_schemes: list[list[dict]] = []
    adapter.schemesLoaded.connect(loaded_schemes.append)
    loaded: list[tuple[str, int]] = []
    adapter.schemeLoaded.connect(lambda name, count: loaded.append((name, count)))

    adapter._on_scheme_imported("小鹤")

    assert imported == ["小鹤"]
    assert len(pool.started_workers) == 2
    pool.started_workers[0].run()
    pool.started_workers[1].run()
    assert loaded_schemes == [[{"name": "小鹤", "entryCount": 2}]]
    assert loaded == [("小鹤", 2)]
    assert adapter.current_scheme == "小鹤"
    gateway.list_schemes.assert_called_once_with()
    gateway.load_scheme.assert_called_once_with("小鹤")


# C importScheme 成功路（85-91 行）：导入 worker 成功后走 _on_scheme_imported
def test_adr608_import_scheme_success_chains_reload() -> None:
    adapter, gateway, pool = _build_adapter()
    gateway.import_scheme.return_value = "小鹤"
    gateway.list_schemes.return_value = [ZitiScheme(name="小鹤", entry_count=2)]
    gateway.load_scheme.return_value = _scheme_data()
    imported: list[str] = []
    adapter.schemeImported.connect(imported.append)
    loaded: list[tuple[str, int]] = []
    adapter.schemeLoaded.connect(lambda name, count: loaded.append((name, count)))
    failed: list[str] = []
    adapter.schemeImportFailed.connect(failed.append)

    adapter.importScheme("/tmp/a.txt")
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert imported == ["小鹤"]
    assert failed == []
    assert len(pool.started_workers) == 3
    pool.started_workers[1].run()
    pool.started_workers[2].run()
    assert loaded == [("小鹤", 2)]
    gateway.import_scheme.assert_called_once_with("/tmp/a.txt")


# D importScheme 失败路（85-91 行失败弧）：gateway 抛错 → 带前缀的失败信号
def test_adr608_import_scheme_failure_emits_prefixed_message() -> None:
    adapter, gateway, pool = _build_adapter()
    gateway.import_scheme.side_effect = RuntimeError("boom")
    failed: list[str] = []
    adapter.schemeImportFailed.connect(failed.append)
    imported: list[str] = []
    adapter.schemeImported.connect(imported.append)

    adapter.importScheme("/tmp/a.txt")
    pool.started_workers[0].run()

    assert failed == ["导入字提示方案失败：操作未完成，请稍后重试"]  # ADR-638
    assert imported == []
    assert len(pool.started_workers) == 1


# E setEnabled 同值早退（96 行）：不发信号、不改状态
def test_adr608_set_enabled_same_value_is_noop() -> None:
    adapter, _, _ = _build_adapter()
    changes: list[bool] = []
    adapter.zitiStateChanged.connect(lambda: changes.append(adapter.enabled))

    adapter.setEnabled(False)
    assert changes == []
    assert adapter.enabled is False

    adapter.setEnabled(True)
    adapter.setEnabled(True)
    assert changes == [True]
    assert adapter.enabled is True

    adapter.setEnabled(False)
    assert changes == [True, False]


# F get_hint 空串早退（103 行）+ 多字取首字
def test_adr608_get_hint_empty_string_returns_empty() -> None:
    adapter, gateway, pool = _build_adapter()
    gateway.load_scheme.return_value = _scheme_data()

    adapter.loadScheme("小鹤")
    pool.started_workers[0].run()

    assert adapter.get_hint("") == ""
    assert adapter.get_hint("一二") == "yi"
    assert adapter.loaded_count == 2
