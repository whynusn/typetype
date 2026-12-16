"""ADR-692 收口：自然序归单点（折叠后按数字数值排）。

旧口径只有练单器一处自然序（且只 lower），本地文章/字体/
字提示（dedupe_by_stem 尾序）/发现页名称与标签全是码点序：
第 10 章排第 2 章前、B1 排 a2 前、全角第２章沉到半角之后。
本文件锁死 Python 单点（utils.text_normalize.natural_sort_key）
与 QML 单点（helpers/NaturalSort.js，QJSEngine 实跑）样本
排序一致，并实测四处接线（本地文章/练单器/字体/字提示）。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

from src.backend.integration.file_font_repository import FileFontRepository
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.utils.text_normalize import natural_sort_key

ROOT = Path(__file__).resolve().parents[1]

# 双实现一致性样本：数字位宽/前导零/大小写/全角/兼容数字/
# casefold 差异点/星平面字（码点序 vs UTF-16 码元序分叉点）
PARITY_SAMPLES = [
    "第10章",
    "第2章",
    "第1章",
    "第２章",
    "第①章",
    "a2",
    "A10",
    "B1",
    "01",
    "1",
    "001",
    "hub9",
    "hub10",
    "Straße2",
    "strasse10",
    "\U00010000x",
    "\ue000x",
    "唐诗",
    "",
    "9" * 40,
    "1" + "0" * 40,
]


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/NaturalSort.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def test_chapters_and_case_and_fullwidth_order():
    names = ["第10章", "B1", "第2章", "a2", "第２章", "A10", "第1章"]
    assert sorted(names, key=natural_sort_key) == [
        "a2",
        "A10",
        "B1",
        "第1章",
        "第2章",
        "第２章",
        "第10章",
    ]


def test_leading_zeros_tie_break_by_original_deterministically():
    # 折叠后数值相等：原文码点序收尾，与输入顺序无关
    forward = sorted(["1", "001", "01"], key=natural_sort_key)
    backward = sorted(["01", "001", "1"], key=natural_sort_key)
    assert forward == backward == ["001", "01", "1"]


def test_huge_digit_runs_do_not_overflow():
    # 远程名称可带数千位数字：不走 int()，不撞转换上限
    big = "hub" + "9" * 5000
    bigger = "hub1" + "0" * 5000
    assert sorted([bigger, big], key=natural_sort_key) == [big, bigger]


def test_js_sort_parity_with_python(engine):
    expr = "({}).sort(compareNatural)".format(
        json.dumps(PARITY_SAMPLES, ensure_ascii=False)
    )
    result = engine.evaluate(expr)
    assert not result.isError(), result.toString()
    js_sorted = [result.property(i).toString() for i in range(len(PARITY_SAMPLES))]
    assert js_sorted == sorted(PARITY_SAMPLES, key=natural_sort_key)


def test_local_articles_natural_order(tmp_path: Path):
    for name in ("第10章.txt", "第2章.txt", "第1章.txt"):
        (tmp_path / name).write_text("正文", encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    assert [item.title for item in repo.list_articles()] == [
        "第1章",
        "第2章",
        "第10章",
    ]


def test_trainer_font_ziti_natural_order(tmp_path: Path):
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    for name in ("词库10.txt", "词库2.txt"):
        (trainer_dir / name).write_text("词\n", encoding="utf-8")
    trainers = FileTrainerRepository(trainer_dir).list_trainers()
    assert [t.trainer_id for t in trainers] == ["词库2", "词库10"]

    font_dir = tmp_path / "fonts"
    font_dir.mkdir()
    for name in ("Font10.ttf", "font2.ttf"):
        (font_dir / name).write_bytes(b"\x00\x01\x00\x00")
    fonts = FileFontRepository(font_dir).list_fonts()
    assert [f.name for f in fonts] == ["font2", "Font10"]

    ziti_dir = tmp_path / "ziti"
    ziti_dir.mkdir()
    for name in ("方案10.txt", "方案2.txt"):
        (ziti_dir / name).write_text("唐\ttang\n", encoding="utf-8")
    schemes = FileZitiRepository(ziti_dir).list_schemes()
    assert [s.name for s in schemes] == ["方案2", "方案10"]


def test_wiring_surfaces_use_single_point():
    dialog = (ROOT / "src/qml/hub/HubRegistryDiscoveryDialog.qml").read_text(
        encoding="utf-8"
    )
    assert 'import "../helpers/NaturalSort.js" as NaturalSort' in dialog
    assert "out.sort(NaturalSort.compareNatural)" in dialog
    assert "NaturalSort.compareNatural(an, bn)" in dialog
    assert "an < bn" not in dialog

    trainer = (ROOT / "src/backend/integration/file_trainer_repository.py").read_text(
        encoding="utf-8"
    )
    assert "natural_sort_key(path.name)" in trainer
    assert "_natural_key" not in trainer
