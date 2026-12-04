"""ADR-541: src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-540 轮，
hidden_files/coverage_adr540_src.txt）。五处均为 90%+ 近失模块，
各剩 1-2 处行缺失或未走完弧：

- file_ziti_repository.py 94%：import_scheme 源文件已在方案目录
  时的跳过复制弧（37->39）、方案目录不存在时的 return []（53 行）、
  _path_for_scheme 名字不匹配继续扫描的弧（65->64）、_parse_hints
  空字/空提示跳过的弧（85->78）。
- wenlai_dto.py 94%：difficulty_text 无难度标签时的 return ""（56 行）、
  progress_text mark 无 "-" 时的 return mark（63 行）。
- dsl_crypto.py 96%：aes_cbc_decrypt 里 except DslValueError 的原样
  重抛（73 行）。
- snapshot_schedule.py 96%：dropped_source_authorities 里空快照列表
  的 continue（94 行）。
- update_worker.py 98%：_check 节流已过期继续检查的弧（82->88）——
  本机 monotonic 仅数百秒，既有自动检查测试实际恒走节流分支。

生产代码一字未动，只加测试锁定上述防卫/回退语义。
"""

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.models.dto.wenlai_dto import WenlaiText
from src.backend.ott_sdk.dsl_crypto import aes_cbc_decrypt
from src.backend.ott_sdk.dsl_value import DslValueError
from src.backend.ott_sdk.snapshot_schedule import dropped_source_authorities
from src.backend.presentation.adapters.update_adapter import UpdateAdapter
from src.backend.workers.update_worker import UpdateWorker

_KEY = b"c9ec834c80f77237"
_IV = b"db4d6bfde3057dca"


# ------------------------------------------------------- file_ziti_repository


def test_import_scheme_source_already_in_scheme_dir_skips_copy(
    tmp_path: Path,
) -> None:
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    source = scheme_dir / "小鹤.txt"
    source.write_text("一\tyi\n", encoding="utf-8")
    repository = FileZitiRepository(scheme_dir)

    assert repository.import_scheme(str(source)) == "小鹤"

    # 未重复复制：内容原样、只登记一次。
    assert source.read_text(encoding="utf-8") == "一\tyi\n"
    assert [(s.name, s.entry_count) for s in repository.list_schemes()] == [("小鹤", 1)]


def test_list_schemes_missing_scheme_dir_returns_empty(tmp_path: Path) -> None:
    repository = FileZitiRepository(tmp_path / "no-such-dir")

    assert repository.list_schemes() == []


def test_load_scheme_name_mismatch_continues_scan_then_raises(
    tmp_path: Path,
) -> None:
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    (scheme_dir / "小鹤.txt").write_text("一\tyi\n", encoding="utf-8")
    repository = FileZitiRepository(scheme_dir)

    # 目录里有方案、但名字对不上：逐个比对后仍报 unknown。
    with pytest.raises(FileNotFoundError, match="unknown ziti scheme"):
        repository.load_scheme("不存在")


def test_parse_hints_skips_bom_only_char_line(tmp_path: Path) -> None:
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    # 字位只剩 BOM：lstrip("\ufeff") 后为空字，该行跳过（85->78 弧）。
    (scheme_dir / "小鹤.txt").write_text("一\tyi\n\ufeff\t提示\n", encoding="utf-8")
    repository = FileZitiRepository(scheme_dir)

    assert repository.load_scheme("小鹤").hints == {"一": "yi"}


def test_parse_hints_skips_empty_hint_line(tmp_path: Path) -> None:
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    # 提示位只有空白：strip 后为空提示，该行跳过（85->78 弧）。
    (scheme_dir / "小鹤.txt").write_text("一\tyi\n二\t \n", encoding="utf-8")
    repository = FileZitiRepository(scheme_dir)

    assert repository.load_scheme("小鹤").hints == {"一": "yi"}


# ---------------------------------------------------------------- wenlai_dto


def test_difficulty_text_empty_without_label() -> None:
    text = WenlaiText(title="标题", content="内容")

    assert text.difficulty_text == ""


def test_progress_text_mark_without_dash_returns_mark() -> None:
    assert WenlaiText(title="t", content="c", mark="3").progress_text == "3"
    # 无 "-" 分支直接返回 mark，不受 sort_num 影响（对照）。
    assert WenlaiText(title="t", content="c", mark="3", sort_num=5).progress_text == "3"


# --------------------------------------------------------------- dsl_crypto


def test_decrypt_short_key_reraises_dsl_value_error() -> None:
    # key 长度非法：_aes_cbc_cipher 抛 DslValueError，decrypt 侧原样重抛
    # （73 行），不包进通用 except 改写。
    with pytest.raises(DslValueError):
        aes_cbc_decrypt(b"short", _IV, b"x" * 16)


def test_decrypt_short_iv_reraises_dsl_value_error() -> None:
    with pytest.raises(DslValueError):
        aes_cbc_decrypt(_KEY, b"short", b"x" * 16)


# --------------------------------------------------------- snapshot_schedule


def test_dropped_sources_skips_empty_snapshot_list() -> None:
    grouped = {
        "empty": [],
        "gone": [
            {"entry_id": "e1", "_repo_url": "https://example.com/repo"},
        ],
    }

    assert dropped_source_authorities(
        grouped,
        {"live"},
        {"https://example.com/repo"},
    ) == {"gone"}


# ------------------------------------------------------------- update_worker


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


@pytest.fixture(autouse=True)
def _reset_throttle():
    UpdateWorker.last_check_at = 0.0
    yield
    UpdateWorker.last_check_at = 0.0


def _build_adapter():
    checker = MagicMock()
    config = MagicMock()
    config.update.mirrors = []
    config.update.check_interval_hours = 24
    adapter = UpdateAdapter(update_checker=checker, runtime_config=config)
    adapter._thread_pool = _DummyThreadPool()
    return adapter, checker


def test_auto_check_unthrottled_after_interval_calls_checker() -> None:
    adapter, checker = _build_adapter()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    info = MagicMock()
    info.version = "9.9.9"
    checker.check_for_update.return_value = info
    # 上次检查在 25 小时前：已过 24h 间隔，不再节流（82->88 弧）。
    UpdateWorker.last_check_at = time.monotonic() - 25 * 3600
    before = time.monotonic()

    adapter.start_auto_check()
    worker = adapter._thread_pool.started_workers[0]
    worker.run()

    checker.check_for_update.assert_called_once()
    assert results == [(True, "9.9.9", "")]
    assert UpdateWorker.last_check_at >= before
