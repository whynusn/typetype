# ADR-1009: SCXML .scxml 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SCXML 展开 + cli_args/bridge 承接面。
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
（ADR-1006）、XProc（ADR-1007）与 XQuery
（ADR-1008），唯 SCXML .scxml 全路不认
——状态图只能在文本编辑器里逐行看。格式
事实：.scxml 是 W3C SCXML 状态图（scxml
根带 version/datamodel/initial，
state/parallel/final/history 是状态，
transition 带 event/cond/target，
datamodel/data 是数据，onentry/onexit/
transition/invoke 里是赋值/发送/日志等
可执行内容）。有界 XML 扫描，零新依赖，
不跟随外部 src、不联网拉取、不运行状态
机。

## 决策

- **认的形**：.scxml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对、缺 version、没有状
  态、转换无事件无条件无目标、根下转换、
  数据缺 id、参数缺 name 或缺值、赋值缺
  location、发送/抛出缺事件、取消缺
  sendid、日志无 label 无 expr、条件缺
  cond、逐个缺 array/item、历史缺 id、
  调用无 type 无 src、未知 SCXML 元素、
  语法损坏整份拒绝，不按后缀猜。
- **正文口径**：根声明（名/版本/数据模型/
  初始/绑定）作首行；状态/并行状态/终态/
  历史逐行，转换逐行（事件、条件、到目
  标、类型）；初始、进入、退出、调用（类
  型与外部文件名）、定稿、完成数据逐行展
  开；数据模型与数据（id/表达式/外部文件
  名/内联文字）、脚本（外部文件名或内联文
  字）逐行；赋值/发送/取消/日志/抛出/条
  件/否则如果/否则/逐个逐行，参数与内容
  逐行；外来元素出文字。外部 src 只出文
  件名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  scxml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有建模格式口
  径）。行/字数封顶同 XQuery（100000 行 /
  16000000 字），文件封顶 64MiB，XML 走
  _parse_outline_xml 有界单点（ENTITY 声
  明拒绝、GBK 编码声明回落）。
- **没有可抽文字不认**：只有根声明与数据模
  型、没有状态的文档整份拒绝，调用方按空
  包承接。

## 验证

新增守卫（状态/转换/数据模型/历史/终态、
并行/调用/定稿/可执行内容、初始/脚本/外
来说明/无命名空间、GBK 编码、坏形拒绝、
文件夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展开、桥
接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态执
行与全量分片结果见提交信息。本阶段无可见
界面变化（过滤器后缀除外），无截图。
