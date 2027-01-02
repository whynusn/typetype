"""TOP .top/.itp 导入（ADR-1181）。

盘点：结构族已认至
PRMTOP，唯 GROMACS
拓扑形 .top/.itp 全
路不认。严格对账单
元：[ section ] 分
节合法、单例节不重
复、分子内子节可重
复合并但条目不重
复、atoms 编号连
续、残基号/电荷/质
量有限、键/角/二面
角索引在原子范围内
同条不重复、
molecules 引用已定
义分子类型（有
#include 时外部定义
如实标注）；#include
只记录不跟随读取外
部文件；抽成单个纯
文本 .txt 进同一缓
存与文本预览队列，
不做力场计算；顶层
拖放/粘贴/命令行/转
发、文本对话框、文
件夹内成员都认；压
缩包内成员不递归。
测试数据手写同形拓
扑（含 GBK）。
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


_TOP = """; 演示拓扑
#include "amber99sb-ildn.ff/forcefield.itp"

[ moleculetype ]
Protein 3

[ atoms ]
1 N 1 MET N 1 -0.3 14.007
2 CA 1 MET CA 2 0.21 12.011
3 C 1 MET C 3 0.51 12.011
4 O 2 HOH O 4 -0.834 15.9994

[ bonds ]
1 2 1 0.145 300
2 3 1

[ pairs ]
1 3 1

[ angles ]
1 2 3 1 109.5 50

[ dihedrals ]
1 2 3 4 9 0 1 3

#ifdef POSRES
[ position_restraints ]
1 1 1000 1000 1000
#endif

#include "amber99sb-ildn.ff/tip3p.itp"

[ system ]
演示体系

[ molecules ]
Protein 1
SOL 100
"""

_EXPECTED = [
    "TOP 拓扑 demo",
    "包含 amber99sb-ildn.ff/forcefield.itp（未跟随读取）",
    "分子类型 Protein 排除邻居 3",
    "原子 4 个",
    "原子 1 N 类型 N 残基 1 MET 电荷组 1 电荷 -0.3 质量 14.007",
    "原子 2 CA 类型 CA 残基 1 MET 电荷组 2 电荷 0.21 质量 12.011",
    "原子 3 C 类型 C 残基 1 MET 电荷组 3 电荷 0.51 质量 12.011",
    "原子 4 O 类型 O 残基 2 HOH 电荷组 4 电荷 -0.834 质量 15.9994",
    "键 2 条",
    "键 1-2 函数 1 参数 0.145 300",
    "键 2-3 函数 1",
    "对 1 条",
    "对 1-3 函数 1",
    "角 1 条",
    "角 1-2-3 函数 1 参数 109.5 50",
    "二面角 1 条",
    "二面角 1-2-3-4 函数 9 参数 0 1 3",
    "位置约束 1 条",
    "位置约束 原子 1 函数 1 力常数 1000 1000 1000",
    "包含 amber99sb-ildn.ff/tip3p.itp（未跟随读取）",
    "体系 演示体系",
    "分子组成 2 种",
    "分子 Protein 1 个",
    "分子 SOL 100 个（外部定义）",
]

_ITP = """[ defaults ]
1 2 yes 0.5 0.8333

[ atomtypes ]
CT 6 12.011 0.0 A 0.33967 0.45773
HC HC 1 1.008 0.0 A 0.26465 0.06569

[ bondtypes ]
CT HC 1 0.109 284512

[ constrainttypes ]
CT HC 1 0.109

[ angletypes ]
HC CT HC 1 109.5 276.144

[ dihedraltypes ]
HC CT CT HC 9 0.0 1.0 3

[ pairtypes ]
CT HC 1 0.3 0.1

[ nonbond_params ]
CT HC 1 0.3 0.1
"""

_ITP_EXPECTED = [
    "TOP 拓扑 demo",
    "默认参数 非键函数 1 组合规则 2 生成对 yes fudgeLJ 0.5 fudgeQQ 0.8333",
    "原子类型 2 种",
    "原子类型 CT 原子序数 6 质量 12.011 电荷 0.0 类型 A sigma 0.33967 epsilon 0.45773",
    "原子类型 HC 键合类型 HC 原子序数 1 质量 1.008 电荷 0.0 类型 A sigma 0.26465 epsilon 0.06569",
    "键类型 1 种",
    "键类型 CT-HC 函数 1 参数 0.109 284512",
    "约束类型 1 种",
    "约束类型 CT-HC 函数 1 参数 0.109",
    "角类型 1 种",
    "角类型 HC-CT-HC 函数 1 参数 109.5 276.144",
    "二面角类型 1 种",
    "二面角类型 HC-CT-CT-HC 函数 9 参数 0.0 1.0 3",
    "对类型 1 种",
    "对类型 CT-HC 函数 1 参数 0.3 0.1",
    "非键参数 1 种",
    "非键参数 CT-HC 函数 1 参数 0.3 0.1",
]


def _write_doc(path, document=_TOP):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_top(tmp_path):
    path = _write_doc(tmp_path / "demo.TOP")
    assert _lines(path) == _EXPECTED


def test_itp_forcefield_sections(tmp_path):
    path = _write_doc(tmp_path / "demo.itp", _ITP)
    assert _lines(path) == _ITP_EXPECTED


def test_gbk_encoded_top(tmp_path):
    path = tmp_path / "demo.top"
    path.write_bytes(_TOP.encode("gbk"))
    assert "体系 演示体系" in _lines(path)


def test_include_not_followed(tmp_path):
    secret = tmp_path / "secret.itp"
    secret.write_text(
        "[ moleculetype ]\nSecret 3\n\n[ atoms ]\n1 X 1 SEC X 1 0 1\n",
        encoding="utf-8",
    )
    document = _TOP.replace(
        '#include "amber99sb-ildn.ff/forcefield.itp"',
        f'#include "{secret}"',
    )
    path = _write_doc(tmp_path / "demo.top", document)
    lines = _lines(path)
    assert not any("Secret" in line for line in lines)
    assert lines[1] == f"包含 {secret}（未跟随读取）"


def test_bad_shape_rejected(tmp_path):
    no_include = _TOP.replace('#include "amber99sb-ildn.ff/forcefield.itp"\n', "")
    no_include = no_include.replace('#include "amber99sb-ildn.ff/tip3p.itp"\n', "")
    cases = {
        "empty.top": "",
        "comment-only.top": "; 只有注释\n",
        "unknown-section.top": _TOP + "\n[ foo ]\n1 2\n",
        "duplicate-defaults.top": _ITP + "\n[ defaults ]\n1 2 yes 0.5 0.8333\n",
        "defaults-values.top": _ITP.replace("1 2 yes", "3 2 yes"),
        "atomtypes-ptype.top": _ITP.replace("0.0 A 0.33967", "0.0 Z 0.33967"),
        "bondtypes-fields.top": _ITP.replace("CT HC 1 0.109 284512", "CT HC 1 0.109"),
        "data-outside-section.top": "Protein 3\n" + _TOP,
        "atoms-numbering.top": _TOP.replace("2 CA 1 MET", "3 CA 1 MET"),
        "atoms-fields.top": _TOP.replace(
            "1 N 1 MET N 1 -0.3 14.007", "1 N 1 MET N 1 -0.3"
        ),
        "charge-nan.top": _TOP.replace("-0.3 14.007", "nan 14.007"),
        "mass-negative.top": _TOP.replace("-0.3 14.007", "-0.3 -14.007"),
        "residue-name.top": _TOP.replace("2 CA 1 MET", "2 CA 1 ALA"),
        "bond-range.top": _TOP.replace("1 2 1 0.145 300", "1 9 1 0.145 300"),
        "bond-self.top": _TOP.replace("1 2 1 0.145 300", "1 1 1 0.145 300"),
        "bond-duplicate.top": _TOP.replace("2 3 1\n", "2 1 1\n"),
        "angle-duplicate.top": _TOP.replace(
            "[ angles ]\n1 2 3 1 109.5 50",
            "[ angles ]\n1 2 3 1 109.5 50\n3 2 1 1 109.5 50",
        ),
        "dihedral-repeat.top": _TOP.replace("1 2 3 4 9", "1 2 3 3 9"),
        "posres-negative.top": _TOP.replace(
            "1 1 1000 1000 1000", "1 1 -1000 1000 1000"
        ),
        "molecules-undefined.top": no_include,
        "molecules-zero.top": _TOP.replace("SOL 100", "SOL 0"),
        "molecules-duplicate.top": _TOP.replace("SOL 100", "Protein 2"),
        "system-without-molecules.top": _TOP.split("[ molecules ]")[0],
        "moleculetype-duplicate.top": _TOP.replace(
            "[ system ]", "[ moleculetype ]\nProtein 3\n\n[ system ]"
        ),
        "moleculetype-no-atoms.top": "[ moleculetype ]\nSolo 3\n",
        "subsection-outside.top": "[ bonds ]\n1 2 1\n",
        "include-unquoted.top": _TOP.replace(
            '#include "amber99sb-ildn.ff/forcefield.itp"',
            "#include amber99sb-ildn.ff/forcefield.itp",
        ),
        "ifdef-unclosed.top": _TOP.replace("#endif\n", ""),
        "else-without-ifdef.top": _TOP + "#else\n",
        "unknown-directive.top": _TOP + "#pragma once\n",
        "trailing-garbage.top": _TOP + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.top")
    (folder / "3.itp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_top_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.top")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.top")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_top_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.top")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TOP .top/.itp" in usage_text("0.0.0")

    bad = tmp_path / "bad.itp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TOP 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TOP" in decision.stderr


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


def test_text_dialog_top_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.top")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.ITP", _ITP)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "TOP 拓扑 demo"
