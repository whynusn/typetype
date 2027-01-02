"""CoNLL-U Plus .conllup 导入（ADR-1153）。

盘点：标注族已认至
BIOES/BILOU，唯带扩展
列的 CoNLL-U Plus
.conllup 全路不认。严
格对账单元：首行
global.columns 声明
十列标准列加命名空间
扩展列、词行列数与声
明一致、编号连续、词
性走 UD 白名单、每句
恰一个根；声明缺失/
不在首行/无扩展列/扩
展列形不合规、列数不
齐、编号跳号、双根整
份拒绝，标注抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做句法分析；顶层拖放/
粘贴/命令行/转发、文
本对话框、文件夹内成
员都认；压缩包内成员
不递归。测试数据手写
同形结构（含 GBK）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


_GLOBAL = (
    "# global.columns = ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL DEPS MISC"
    " PARSEME:MWE\n"
)
_DOCUMENT = (
    _GLOBAL
    + "# sent_id = s1\n"
    + "# text = 张三来了。\n"
    + "1\t张三\t张三\tPROPN\tNR\t_\t2\tnsubj\t_\t_\t*\n"
    + "2\t来\t来\tVERB\tVV\t_\t0\troot\t_\t_\t1:VID\n"
    + "3\t了\t了\tPART\tAS\t_\t2\taux\t_\t_\t_\n"
    + "4\t。\t。\tPUNCT\tPU\t_\t2\tpunct\t_\t_\t_\n"
    + "\n"
    + "1\t他\t他\tPRON\tPN\t_\t2\tnsubj\t_\t_\t_\n"
    + "2\t走\t走\tVERB\tVV\t_\t0\troot\t_\t_\t_\n"
)
_EXPECTED = [
    "CoNLL-U Plus 标注句 ref",
    "列：ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL DEPS MISC PARSEME:MWE",
    "[s1] 张三来了。",
    "  张三 / PROPN / nsubj→2 / PARSEME:MWE=*",
    "  来 / VERB / root→0 / PARSEME:MWE=1:VID",
    "  了 / PART / aux→2",
    "  。 / PUNCT / punct→2",
    "他 走",
    "  他 / PRON / nsubj→2",
    "  走 / VERB / root→0",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conllup(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLUP")
    assert _lines(path) == _EXPECTED


def test_gbk_two_extra_columns(tmp_path):
    document = (
        "# global.columns = ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL DEPS MISC"
        " PARSEME:MWE NER:TAG\n"
        "1\t李四\t李四\tPROPN\tNR\t_\t0\troot\t_\t_\t_\tB-PER\n"
    )
    path = tmp_path / "ref.conllup"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[-1] == "  李四 / PROPN / root→0 / NER:TAG=B-PER"


def test_plain_conllu_shape_rejected(tmp_path):
    # 无 global.columns 的普通十列形不是 Plus，整份拒绝。
    document = "1\t他\t他\tPRON\tPN\t_\t0\troot\t_\t_\n"
    path = _write_doc(tmp_path / "ref.conllup", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    token = "1\t他\t他\tPRON\tPN\t_\t0\troot\t_\t_\t_\n"
    cases = {
        "empty.conllup": "",
        "global-only.conllup": _GLOBAL,
        "global-not-first.conllup": "# sent_id = s1\n" + _GLOBAL + token,
        "global-repeated.conllup": _GLOBAL + _GLOBAL + token,
        "no-extra.conllup": (
            "# global.columns = ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL"
            " DEPS MISC\n" + token
        ),
        "extra-lower.conllup": _GLOBAL.replace("PARSEME:MWE", "parseme:mwe") + token,
        "extra-no-ns.conllup": _GLOBAL.replace("PARSEME:MWE", "MWE") + token,
        "extra-dup.conllup": _GLOBAL.replace("\n", " PARSEME:MWE\n") + token,
        "standard-reordered.conllup": _GLOBAL.replace("FORM LEMMA", "LEMMA FORM")
        + token,
        "short-row.conllup": _GLOBAL + "1\t他\t他\tPRON\n",
        "long-row.conllup": _GLOBAL + token.rstrip("\n") + "\textra\n",
        "space-separated.conllup": _GLOBAL + token.replace("\t", " "),
        "id-skip.conllup": _GLOBAL + token.replace("1\t", "2\t", 1),
        "bad-upos.conllup": _GLOBAL + token.replace("PRON", "NOUNX"),
        "two-roots.conllup": _GLOBAL
        + token
        + "2\t走\t走\tVERB\tVV\t_\t0\troot\t_\t_\t_\n",
        "head-out-of-range.conllup": _GLOBAL
        + token.replace("\t0\troot", "\t9\tnsubj")
        + "2\t走\t走\tVERB\tVV\t_\t0\troot\t_\t_\t_\n",
        "comment-after-tokens.conllup": _GLOBAL + token + "# text = 他\n",
        "dup-sent-id.conllup": _GLOBAL
        + "# sent_id = s1\n"
        + token
        + "\n# sent_id = s1\n"
        + token,
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conllup")
    (folder / "3.conllup").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conllup_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conllup")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conllup")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conllup_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conllup")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-U Plus .conllup" in usage_text("0.0.0")

    bad = tmp_path / "bad.conllup"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-U Plus 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-U Plus" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_conllup_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conllup")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLLUP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-U Plus 标注句 ref"
