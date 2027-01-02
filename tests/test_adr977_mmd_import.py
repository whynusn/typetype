"""Mermaid 图导入（ADR-977）。

盘点：图表侧已认 drawio/
Excalidraw/SVG、GraphML 与
GEXF/XGMML/TGF/Graphviz/
Pajek/SIF/LEDA/Tulip/GUESS/
UCINET DL 图数据（ADR-966
至 ADR-975）、PlantUML 图
（ADR-976），唯 Mermaid 的
.mmd/.mermaid 全路不认——节
点与消息只能在编辑器里逐行
复制。格式实为纯文本图示源
码（首行图类型，流程/时序/
类/状态/ER/甘特/饼图/思维导
图等文字全在源码里）。改：
有界解析抽节点/消息成单个纯
文本 .txt 进同一缓存与文本
预览队列；顶层拖放/粘贴/命
令行/转发、文本对话框、文
件夹内成员都认；形不符/没
有可抽文字不认，压缩包内成
员不递归。测试数据手写同形
结构（含别名/分组/思维导
图/GBK 编码）。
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
    "---\n"
    "title: 登录流程\n"
    "---\n"
    "flowchart TD\n"
    "    A[打开页面] --> B{已登录?}\n"
    "    B -->|是| C[进入首页]\n"
    "    B -- 否 --> D[跳转登录]\n"
    "    subgraph sub[子流程]\n"
    "        D --> E((完成))\n"
    "    end\n"
    "    classDef warn fill:#fff\n"
    "    %% 注释不进正文\n"
)
_EXPECTED = [
    "登录流程",
    "打开页面 → 已登录?",
    "已登录? → 进入首页：是",
    "已登录? → 跳转登录：否",
    "子流程",
    "跳转登录 → 完成",
]


def _write_graph(path, document=_GRAPH):
    path.write_text(document, encoding="utf-8")
    return path


def test_flowchart_frontmatter_edges_and_subgraph(tmp_path):
    # 前置元数据标题、节点形标
    # 签、管道/内嵌边标签与分组
    # 逐行出，样式与注释不进正
    # 文。
    path = _write_graph(tmp_path / "graph.mmd")
    assert _lines(path) == _EXPECTED


def test_sequence_aliases_alt_and_note(tmp_path):
    # 别名回指声明标签、alt/
    # else 标签与注释逐行出；
    # 大写后缀同口径。
    document = (
        "sequenceDiagram\n"
        "    actor U as 用户\n"
        "    participant Auth as 认证服务\n"
        "    U->>Auth: 提交账号\n"
        "    alt 密码正确\n"
        "        Auth-->>U: 登录成功\n"
        "    else 密码错误\n"
        "        Auth-->>U: 提示重试\n"
        "    end\n"
        "    Note over U,Auth: 记录日志\n"
    )
    path = _write_graph(tmp_path / "GRAPH.MMD", document)
    assert _lines(path) == [
        "用户",
        "认证服务",
        "用户 → 认证服务：提交账号",
        "密码正确",
        "认证服务 → 用户：登录成功",
        "密码错误",
        "认证服务 → 用户：提示重试",
        "记录日志",
    ]


def test_class_and_state_diagrams(tmp_path):
    # 类成员与关系、状态迁移与
    # 多行注释逐行出。
    document = (
        "classDiagram\n"
        "    class 订单 {\n"
        "        +String 编号\n"
        "        +提交()\n"
        "    }\n"
        "    class 客户\n"
        '    客户 "1" -- "*" 订单 : 拥有\n'
    )
    path = _write_graph(tmp_path / "class.mermaid", document)
    assert _lines(path) == [
        "订单",
        "String 编号",
        "提交()",
        "客户",
        "客户 — 订单：拥有",
    ]
    document = (
        "stateDiagram-v2\n"
        "    [*] --> 待支付\n"
        "    待支付 --> 已支付: 付款\n"
        "    已支付 --> [*]\n"
        '    state "处理中" as doing\n'
        "    已支付 --> doing\n"
        "    note right of doing\n"
        "        正在打包\n"
        "    end note\n"
    )
    path = _write_graph(tmp_path / "state.mmd", document)
    assert _lines(path) == [
        "起点 → 待支付",
        "待支付 → 已支付：付款",
        "已支付 → 终点",
        "处理中",
        "已支付 → 处理中",
        "正在打包",
    ]


def test_er_gantt_and_pie(tmp_path):
    # 实体属性注释、甘特分段任
    # 务与饼图标签逐行出，日期
    # 与数值不进正文。
    document = (
        "erDiagram\n"
        '    CUSTOMER["客户"] {\n'
        '        string name PK "姓名"\n'
        '        string email "邮箱"\n'
        "    }\n"
        "    ORDER {\n"
        "        int id PK\n"
        "    }\n"
        '    CUSTOMER ||--o{ ORDER : "下单"\n'
    )
    path = _write_graph(tmp_path / "er.mmd", document)
    assert _lines(path) == [
        "客户",
        "name：姓名",
        "email：邮箱",
        "ORDER",
        "id",
        "客户 — ORDER：下单",
    ]
    document = (
        "gantt\n"
        "    title 项目计划\n"
        "    dateFormat YYYY-MM-DD\n"
        "    section 设计\n"
        "    需求分析 :done, a1, 2024-01-01, 3d\n"
        "    原型设计 :active, a2, after a1, 2d\n"
    )
    path = _write_graph(tmp_path / "gantt.mmd", document)
    assert _lines(path) == ["项目计划", "设计", "需求分析", "原型设计"]
    document = 'pie showData\n    title 宠物占比\n    "狗" : 40\n    "猫" : 35\n'
    path = _write_graph(tmp_path / "pie.mmd", document)
    assert _lines(path) == ["宠物占比", "狗", "猫"]


def test_mindmap_git_and_timeline(tmp_path):
    # 思维导图节点、git 提交与
    # 分支、时间线事件逐行出。
    document = "mindmap\n  root((中心主题))\n    分支一\n      叶子\n    分支二\n"
    path = _write_graph(tmp_path / "map.mmd", document)
    assert _lines(path) == ["中心主题", "分支一", "叶子", "分支二"]
    document = (
        "gitGraph\n"
        '    commit id: "初始化" tag: "v1"\n'
        "    branch feature\n"
        '    commit id: "新功能"\n'
        "    checkout main\n"
        '    merge feature tag: "v2"\n'
    )
    path = _write_graph(tmp_path / "git.mmd", document)
    assert _lines(path) == [
        "初始化",
        "v1",
        "feature",
        "新功能",
        "main",
        "feature",
        "v2",
    ]
    document = (
        "timeline\n"
        "    title 公司历程\n"
        "    section 早期\n"
        "    2020 : 成立 : 拿到融资\n"
        "    2021 : 上线\n"
    )
    path = _write_graph(tmp_path / "time.mmd", document)
    assert _lines(path) == [
        "公司历程",
        "早期",
        "2020：成立",
        "2020：拿到融资",
        "2021：上线",
    ]


def test_directive_and_style_skipped(tmp_path):
    # %%{init}%% 指令与样式行不
    # 进正文。
    document = (
        '%%{init: {"theme": "dark"}}%%\n'
        "flowchart LR\n"
        "    A[甲] --- B[乙]\n"
        "    style A fill:#f9f\n"
        "    linkStyle 0 stroke:red\n"
    )
    path = _write_graph(tmp_path / "graph.mmd", document)
    assert _lines(path) == ["甲 — 乙"]


def test_gbk_encoded_graph(tmp_path):
    # 中文图常见 GBK，走本地文
    # 本单点解码。
    path = tmp_path / "graph.mmd"
    path.write_bytes(_GRAPH.encode("gbk"))
    assert _lines(path) == _EXPECTED


def test_bad_shape_and_no_text_rejected(tmp_path):
    # 缺图类型头、分组/备选/类
    # 块未闭合、前置元数据未闭
    # 合、只有样式没有文字形不
    # 符整份拒绝。
    cases = {
        "no-header.mmd": "A[甲] --> B[乙]\n",
        "unclosed-subgraph.mmd": "flowchart TD\n subgraph x[组]\n A[甲] --> B[乙]\n",
        "unclosed-alt.mmd": "sequenceDiagram\n alt 条件\n A->>B: 你好\n",
        "unclosed-class.mmd": "classDiagram\n class 甲 {\n  +成员\n",
        "unclosed-frontmatter.mmd": "---\ntitle: 未闭合\nflowchart TD\n A[甲]\n",
        "style-only.mmd": "flowchart TD\n classDef x fill:#fff\n",
        "empty.mmd": "",
    }
    for name, document in cases.items():
        path = _write_graph(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_graph(folder / "2.mmd")
    (folder / "3.mmd").write_text("坏图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mmd_inside_archive_not_recursive(tmp_path):
    inner = _write_graph(tmp_path / "a.mmd")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.mmd")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mmd_accepted_bad_and_cap(tmp_path):
    path = _write_graph(tmp_path / "graph.mmd")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Mermaid 图 .mmd/.mermaid" in usage_text("0.0.0")

    bad = tmp_path / "bad.mmd"
    bad.write_text("坏图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Mermaid 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Mermaid 图" in decision.stderr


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


def test_text_dialog_mmd_expands_and_filter_lists_it(tmp_path):
    path = _write_graph(tmp_path / "graph.mmd")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["graph.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_mmd(tmp_path):
    path = _write_graph(tmp_path / "graph.mmd")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
