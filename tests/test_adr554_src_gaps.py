"""ADR-554：三处近失网关剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-553 轮，hidden_files/coverage_adr553_src.txt）：
- application/gateways/ziti_gateway.py 64%（11 句 / 4 缺失 / 0 分支）：
  __init__ 体（9 行）与三方法直通 return（12、15、18 行）全未覆盖。
- application/gateways/font_gateway.py 69%（13 句 / 4 缺失 / 0 分支）：
  四方法直通 return（12、15、18、21 行）全未覆盖。
- application/gateways/trainer_gateway.py 62%（13 句 / 5 缺失 / 0 分支）：
  __init__ 体（9 行）与四方法直通 return（12、15、18、21 行）全未覆盖。

三模块均为纯转发网关：构造时存仓储、方法原样转发参数并原样返回结果。
本文件用调用记录桩仓储逐方法锁定“转发参数 + 原样返回”，生产代码一字未动，
QML 一字未动。
"""

from __future__ import annotations

from src.backend.application.gateways.font_gateway import FontGateway
from src.backend.application.gateways.trainer_gateway import TrainerGateway
from src.backend.application.gateways.ziti_gateway import ZitiGateway
from src.backend.models.dto.font_entry import FontEntry
from src.backend.models.dto.trainer import TrainerCatalogItem, TrainerLexicon
from src.backend.models.dto.ziti import ZitiScheme, ZitiSchemeData


# ------------------------------------------------------- ZitiGateway


class _StubZitiRepository:
    """可控字提示仓储桩：返回值固定 + 调用记录。"""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.schemes = [ZitiScheme("wubi", 3), ZitiScheme("pinyin", 5)]
        self.data = ZitiSchemeData(ZitiScheme("wubi", 3), {"a": "工"})
        self.imported = "wubi"

    def list_schemes(self) -> list[ZitiScheme]:
        self.calls.append(("list_schemes",))
        return self.schemes

    def load_scheme(self, name: str) -> ZitiSchemeData:
        self.calls.append(("load_scheme", name))
        return self.data

    def import_scheme(self, source_path: str) -> str:
        self.calls.append(("import_scheme", source_path))
        return self.imported


def test_ziti_list_schemes_passthrough() -> None:
    repo = _StubZitiRepository()
    gateway = ZitiGateway(repo)
    assert gateway.list_schemes() is repo.schemes
    assert repo.calls == [("list_schemes",)]


def test_ziti_load_scheme_forwards_name() -> None:
    repo = _StubZitiRepository()
    gateway = ZitiGateway(repo)
    assert gateway.load_scheme("wubi") == repo.data
    assert repo.calls == [("load_scheme", "wubi")]


def test_ziti_import_scheme_forwards_path() -> None:
    repo = _StubZitiRepository()
    gateway = ZitiGateway(repo)
    assert gateway.import_scheme("/tmp/wubi.txt") == "wubi"
    assert repo.calls == [("import_scheme", "/tmp/wubi.txt")]


# ------------------------------------------------------- FontGateway


class _StubFontRepository:
    """可控字体仓储桩：返回值固定 + 调用记录。"""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.fonts = [FontEntry("A", "/fonts/A.ttf", "A.ttf", False)]
        self.paths: dict[str, str | None] = {"A": "/fonts/A.ttf"}
        self.added = FontEntry("B", "/fonts/B.ttf", "B.ttf", False)
        self.removed = True

    def list_fonts(self) -> list[FontEntry]:
        self.calls.append(("list_fonts",))
        return self.fonts

    def get_font_path(self, name: str) -> str | None:
        self.calls.append(("get_font_path", name))
        return self.paths.get(name)

    def add_font(self, source_path: str) -> FontEntry:
        self.calls.append(("add_font", source_path))
        return self.added

    def remove_font(self, name: str) -> bool:
        self.calls.append(("remove_font", name))
        return self.removed


def test_font_list_fonts_passthrough() -> None:
    repo = _StubFontRepository()
    gateway = FontGateway(repo)
    assert gateway.list_fonts() is repo.fonts
    assert repo.calls == [("list_fonts",)]


def test_font_get_font_path_returns_path() -> None:
    repo = _StubFontRepository()
    gateway = FontGateway(repo)
    assert gateway.get_font_path("A") == "/fonts/A.ttf"
    assert repo.calls == [("get_font_path", "A")]


def test_font_get_font_path_returns_none() -> None:
    repo = _StubFontRepository()
    gateway = FontGateway(repo)
    assert gateway.get_font_path("不存在") is None
    assert repo.calls == [("get_font_path", "不存在")]


def test_font_add_font_forwards_path() -> None:
    repo = _StubFontRepository()
    gateway = FontGateway(repo)
    assert gateway.add_font("/tmp/B.ttf") == repo.added
    assert repo.calls == [("add_font", "/tmp/B.ttf")]


def test_font_remove_font_returns_true() -> None:
    repo = _StubFontRepository()
    gateway = FontGateway(repo)
    assert gateway.remove_font("A") is True
    assert repo.calls == [("remove_font", "A")]


def test_font_remove_font_returns_false() -> None:
    repo = _StubFontRepository()
    repo.removed = False
    gateway = FontGateway(repo)
    assert gateway.remove_font("A") is False
    assert repo.calls == [("remove_font", "A")]


# ------------------------------------------------------- TrainerGateway


class _StubTrainerRepository:
    """可控练单器仓储桩：返回值固定 + 调用记录。"""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.trainers = [
            TrainerCatalogItem("t1", "五笔练习", "/data/t1.txt", 10, 1700000000.0)
        ]
        self.lexicon = TrainerLexicon("t1", "五笔练习", "group", (("a", "b"),), 2)
        self.segment = 3

    def list_trainers(self) -> list[TrainerCatalogItem]:
        self.calls.append(("list_trainers",))
        return self.trainers

    def load_lexicon(self, trainer_id: str, group_size: int) -> TrainerLexicon:
        self.calls.append(("load_lexicon", trainer_id, group_size))
        return self.lexicon

    def save_current_segment(self, trainer_id: str, segment_index: int) -> bool:
        self.calls.append(("save_current_segment", trainer_id, segment_index))
        return True  # ADR-684 bool 契约

    def load_current_segment(self, trainer_id: str) -> int | None:
        self.calls.append(("load_current_segment", trainer_id))
        return self.segment


def test_trainer_list_trainers_passthrough() -> None:
    repo = _StubTrainerRepository()
    gateway = TrainerGateway(repo)
    assert gateway.list_trainers() is repo.trainers
    assert repo.calls == [("list_trainers",)]


def test_trainer_load_lexicon_forwards_args() -> None:
    repo = _StubTrainerRepository()
    gateway = TrainerGateway(repo)
    assert gateway.load_lexicon("t1", 5) == repo.lexicon
    assert repo.calls == [("load_lexicon", "t1", 5)]


def test_trainer_save_current_segment_forwards_args() -> None:
    repo = _StubTrainerRepository()
    gateway = TrainerGateway(repo)
    assert gateway.save_current_segment("t1", 2) is True
    assert repo.calls == [("save_current_segment", "t1", 2)]


def test_trainer_load_current_segment_returns_index() -> None:
    repo = _StubTrainerRepository()
    gateway = TrainerGateway(repo)
    assert gateway.load_current_segment("t1") == 3
    assert repo.calls == [("load_current_segment", "t1")]


def test_trainer_load_current_segment_returns_none() -> None:
    repo = _StubTrainerRepository()
    repo.segment = None
    gateway = TrainerGateway(repo)
    assert gateway.load_current_segment("t1") is None
    assert repo.calls == [("load_current_segment", "t1")]
