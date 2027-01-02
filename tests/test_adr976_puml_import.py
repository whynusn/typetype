"""PlantUML 图导入（ADR-976）。

盘点：图表侧已认 drawio/
Excalidraw/SVG（ADR-910 一
线）、GraphML（ADR-947）与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975），唯 PlantUML 的
.puml/.plantuml 全路不认——
参与者与消息只能在编辑器里
逐行复制。格式实为纯文本图
示源码（@start…/@end… 配对
块，时序/类/组件/活动/思维
导图等文字全在源码里）。改：
有界解析抽参与者/消息成单个
纯文本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文件
夹内成员都认；形不符/没有可
抽文字不认，压缩包内成员不
递归。测试数据手写同形结构
（含别名/注释/思维导图/GBK
编码）。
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


_GRAPH = (
    "@startuml\n"
    "title 登录流程\n"
    "actor 用户 as U\n"
    'participant "认证 服务" as Auth\n'
    "database 数据库 as DB\n"
    "U -> Auth: 提交 **账号**\\n密码\n"
    "Auth -> DB: 查询用户\n"
    "DB --> Auth: 用户记录\n"
    "alt 密码正确\n"
    "Auth --> U: 登录成功\n"
    "else 密码错误\n"
    "Auth --> U: 提示重试\n"
    "end\n"
    "note right of Auth\n"
    "记录登录日志\n"
    "end note\n"
    "@enduml\n"
)
_EXPECTED = [
    "登录流程",
    "用户",
    "认证 服务",
    "数据库",
    "用户 → 认证 服务：提交 账号 密码",
    "认证 服务 → 数据库：查询用户",
    "数据库 → 认证 服务：用户记录",
    "密码正确",
    "认证 服务 → 用户：登录成功",
    "密码错误",
    "认证 服务 → 用户：提示重试",
    "记录登录日志",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_sequence_aliases_alt_and_note(tmp_path):
    # 别名回指声明标签、Creole
    # 剥净、alt/else 标签与多行
    # 注释逐行出。
    path = _write_graph(tmp_path / "graph.puml")
    assert _lines(path) == _EXPECTED


def test_class_diagram_members_and_relations(tmp_path):
    # 类声明/成员/关系（含无向
    # 线与反向箭头交换端点）；
    # 大写后缀同口径。
    document = (
        "@startuml\n"
        "class 订单 {\n"
        "  + 编号\n"
        "  + 金额\n"
        "  --\n"
        "  + 提交()\n"
        "}\n"
        "class 客户\n"
        "客户 -- 订单 : 拥有\n"
        "订单 <- 支付 : 结算\n"
        "@enduml\n"
    )
    path = _write_graph(tmp_path / "GRAPH.PUML", document)
    assert _lines(path) == [
        "订单",
        "编号",
        "金额",
        "提交()",
        "客户",
        "客户 — 订单：拥有",
        "支付 → 订单：结算",
    ]


def test_activity_labels_and_conditions(tmp_path):
    # 活动标签 :文字;、泳道与条
    # 件分支标签逐行出，start/
    # stop 不进正文。
    document = (
        "@startuml\n"
        "|用户|\n"
        "start\n"
        ":打开页面;\n"
        "if (已登录?) then (是)\n"
        "  :进入首页;\n"
        "else (否)\n"
        "  :跳转登录;\n"
        "endif\n"
        "stop\n"
        "@enduml\n"
    )
    path = _write_graph(tmp_path / "flow.plantuml", document)
    assert _lines(path) == [
        "用户",
        "打开页面",
        "已登录?",
        "是",
        "进入首页",
        "否",
        "跳转登录",
    ]


def test_mindmap_nodes(tmp_path):
    # 思维导图节点前缀剥净逐行
    # 出。
    document = (
        "@startmindmap\n* 中心主题\n** 分支一\n*** 叶子\n** 分支二\n@endmindmap\n"
    )
    path = _write_graph(tmp_path / "map.puml", document)
    assert _lines(path) == ["中心主题", "分支一", "叶子", "分支二"]


def test_comments_skinparam_and_include_skipped(tmp_path):
    # 注释/skinparam/预处理指令
    # 不进正文，外部 !include 不
    # 读；多图块顺序拼接。
    document = (
        "' 文件头注释\n"
        "@startuml\n"
        "!include common.puml\n"
        "skinparam backgroundColor white\n"
        "/' 块注释\n"
        "第二行 '/\n"
        "Alice -> Bob: 你好\n"
        "@enduml\n"
        "@startuml\n"
        "Bob -> Alice: 再见\n"
        "@enduml\n"
    )
    path = _write_graph(tmp_path / "graph.puml", document)
    assert _lines(path) == ["Alice → Bob：你好", "Bob → Alice：再见"]


def test_legend_divider_and_delay(tmp_path):
    # 图例多行块、分隔与延迟标
    # 签逐行出。
    document = (
        "@startuml\n"
        "Alice -> Bob: 请求\n"
        "== 等待处理 ==\n"
        "... 五分钟后 ...\n"
        "Bob --> Alice: 响应\n"
        "legend\n"
        "实线是请求\n"
        "虚线是响应\n"
        "end legend\n"
        "@enduml\n"
    )
    path = _write_graph(tmp_path / "graph.puml", document)
    assert _lines(path) == [
        "Alice → Bob：请求",
        "等待处理",
        "五分钟后",
        "Bob → Alice：响应",
        "实线是请求",
        "虚线是响应",
    ]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK，走本地文本
    # 单点解码。
    path = tmp_path / "graph.puml"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 缺 @start、块名对不上、未
    # 闭合、注释块未闭合、只有
    # 样式没有文字形不符整份拒
    # 绝。
    cases = {
        "no-start.puml": "Alice -> Bob: 你好\n",
        "mismatch.puml": "@startuml\nAlice -> Bob: 你好\n@endmindmap\n",
        "unclosed.puml": "@startuml\nAlice -> Bob: 你好\n",
        "nested.puml": "@startuml\n@startuml\n@enduml\n@enduml\n",
        "unclosed-note.puml": "@startuml\nnote right\n未闭合\n@enduml\n",
        "style-only.puml": "@startuml\nskinparam monochrome true\n@enduml\n",
        "empty.puml": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.puml")
    (folder / "3.puml").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_puml_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.puml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.puml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_puml_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.puml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PlantUML 图 .puml/.plantuml" in usage_text("0.0.0")

    bad = tmp_path / "bad.puml"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PlantUML 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PlantUML 图" in decision.stderr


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


def test_text_dialog_puml_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.puml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_puml(tmp_path):
    path = _write_graph(tmp_path / "graph.puml")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
