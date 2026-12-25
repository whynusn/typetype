# ADR-1000: Schematron .sch 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Schematron 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）、XML Schema（ADR-998）与 RELAX
NG（ADR-999），唯 Schematron .sch 全路不
认——校验规则文件只能在文本编辑器里逐行
看。格式事实：.sch 是 XML 形校验模式（根
schema，title/p 是人写的说明，ns 声明命名
空间，pattern/rule 是校验规则，assert/
report 带 test 条件与人读的提示消息，
let/param 是变量，phase/active 选规则集，
diagnostics/diagnostic 是诊断说明）。XML
解析复用 _parse_outline_xml 有界单点，零新
依赖。

## 决策

- **认的形**：.sch 后缀（大小写两形，判定一
  律 name.lower().endswith）。有界解析：
  title/p 说明、命名空间、模式（抽象/实例化
  附注）、规则（id/抽象/context）、断言/报
  告（test 条件、diagnostics 引用、提示消
  息，value-of/name 占位随行）、变量/参
  数、扩展、包含（只出文件名，不联网拉
  取）、阶段与启用模式、诊断。XML 损坏、根
  不是 schema、规则缺 context（抽象规则除
  外）、断言缺 test、命名空间/变量/阶段/诊
  断缺必填属性、未知子元素——整份拒绝，不
  按后缀猜。节点封顶 100 万、嵌套深度封顶
  100。
- **正文口径**：title/p 正文逐行出；命名空
  间逐行出，模式/规则逐行出，断言/报告逐
  行出「断言 条件 消息」（占位随行），变
  量/参数、阶段与启用模式、诊断逐行出。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-sch
  缓存进同一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同步。压缩包
  内成员不递归（同既有建模格式口径）。行/
  字数封顶同 RELAX NG（100000 行 /
  16000000 字），文件封顶 64MiB，编码声明
  expat 不认识（如 GBK）时回落网页解码单
  点，ENTITY 声明拒绝防实体膨胀。
- **没有可抽文字不认**：空文件、根不是
  schema、只有说明没有规则、没有可抽文字
  的文本整份拒绝，调用方按空包承接。

## 验证

新增守卫（模式/规则与断言、报告/变量/扩
展、阶段/诊断/包含、抽象模式与参数、GBK
编码声明、坏形拒绝、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话框
过滤器与展开、桥接导入地址与大写后缀）。
目标与相关回归、ruff check/format、ADR 索
引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
