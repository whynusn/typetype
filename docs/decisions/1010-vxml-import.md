# ADR-1010: VoiceXML .vxml 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> VoiceXML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、
Turtle RDF（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG 数据建模（ADR-1003）、ASN.1
（ADR-1004）、WSDL（ADR-1005）、XSLT
（ADR-1006）、XProc（ADR-1007）、XQuery
（ADR-1008）与 SCXML 状态图（ADR-1009），
唯 VoiceXML .vxml 全路不认——语音对话只
能在文本编辑器里逐行看。格式事实：.vxml
是 W3C VoiceXML 语音应用（vxml 根带
version，form/menu 是对话，field/block/
record/transfer/subdialog/object 是表单
项，prompt 是播报提示，grammar 是识别语
法，filled/catch 是填好与事件处理，块内
是赋值/跳转/提交等可执行内容）。有界 XML
扫描，零新依赖，不跟随外部 src/next、不
联网拉取、不运行语音平台。

## 决策

- **认的形**：.vxml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对、缺 version、没有对
  话、表单没有表单项、菜单没有选项、字
  段/录音/转接/子对话/对象缺 name、选
  项无去向、链接无去向、跳转无目标、提
  交无去向、抛出无事件、条件缺 cond、
  逐个缺 array/item、赋值缺 name/expr、
  语法无 src 无规则、规则缺 id、引用规
  则无 uri 无 special、属性缺
  name/value、参数缺 name 或缺值、数据
  缺 name 或 src、转接无 dest、子对话无
  src、未知 VoiceXML 元素、语法损坏整
  份拒绝，不按后缀猜。
- **正文口径**：根声明（版本/根文档/基
  址）作首行；表单/菜单逐行，块/字段/录
  音/转接/子对话/对象/初始逐行；提示文
  字逐行（音频只出文件名、取值出表达
  式、停顿与标记出占位）；语法/规则/择
  一/项/引用规则/词/标签逐行；选项（按
  键/文字/去向）、填好、捕获/错误处理/
  帮助/无输入/不匹配逐行展开；赋值/清
  除/跳转/提交/退出/返回/挂断/日志/抛
  出/条件/否则如果/否则/逐个/重播提示/
  枚举逐行，变量/属性/参数/数据/元信息
  逐行，脚本（外部文件名或内联文字）逐
  行；外来元素出文字。外部 src/next 只
  出文件名不跟随，片段目标原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  vxml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有建模格式口
  径）。行/字数封顶同 SCXML（100000 行 /
  16000000 字），文件封顶 64MiB，XML 走
  _parse_outline_xml 有界单点（ENTITY 声
  明拒绝、GBK 编码声明回落）。
- **没有可抽文字不认**：只有根声明与变量、
  没有对话的文档整份拒绝，调用方按空包
  承接。

## 验证

新增守卫（表单/字段/语法/填好/无输入、
菜单/选项/子对话/转接/提交、录音/字段
选项/外来说明/无命名空间、GBK 编码、坏
形拒绝、文件夹位置与去重、包内不递归、
命令行接受/坏文件/封顶、对话框过滤器与
展开、桥接导入地址与大写后缀）。目标与
相关回归、ruff check/format、ADR 索引/
分层/动态执行与全量分片结果见提交信息。
本阶段无可见界面变化（过滤器后缀除外），
无截图。
