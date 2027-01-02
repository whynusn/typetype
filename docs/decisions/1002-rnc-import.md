# ADR-1002: RELAX NG 紧凑语法 .rnc 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> RNC 展开 + cli_args/bridge 承接面。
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
（ADR-996）、XML Schema（ADR-998）、RELAX NG
XML 形（ADR-999）、Schematron（ADR-1000）与
DTD（ADR-1001），唯 RELAX NG 紧凑语法 .rnc
全路不认——模式定义文件只能在文本编辑器里逐
行看。格式事实：.rnc 是 RELAX NG 的紧凑语
法形（namespace/datatypes 声明、include 包
含、start 与命名定义、element/attribute 名
类与组合器，# 注释与 a:documentation 注解是
人写的说明）。手写有界递归下降扫描，零新依
赖，不展开 include、不联网拉取外部引用。

## 决策

- **认的形**：.rnc 后缀（大小写两形，判定一
  律 name.lower().endswith）。有界解析：
  namespace/default namespace/datatypes
  声明（含 inherit 形）、include（含
  inherit 与覆盖块）、div 分段、start 与命
  名定义（=/|=/&= 三种赋值）、element/
  attribute 名类（任意名/命名空间任意名/
  选择名类/除外名类，关键字名须转义）、
  mixed/list/grammar/external/parent/
  empty/text/notAllowed、引用、数据类型
  （含 string/token 内置形、参数块、除外
  模式）、带类型与不带类型的值、字面量 ~
  拼接与三引号形、组/交叠/选择组合器（同
  层混用不同组合器拒绝）、可选/零或多/一
  或多后缀、注解（文档注解字符串逐行出，
  a:defaultValue 作紧随属性的默认值，其
  余外来注解只验括号配平）。语法损坏、未
  知声明、没有开始或命名定义——整份拒绝，
  不按后缀猜。嵌套深度封顶 50。
- **正文口径**：注释与文档注解逐行出；命名
  空间/数据类型/包含/外部逐行出（包含与外
  部只出文件名）；开始/定义逐行出；元素/
  属性逐行出（属性带注解默认值）；组/交叠/
  选择与可选/零或多/一或多逐行出；引用/父
  引用/文本/空/不允许/混合/列表/语法/分段
  逐行出；数据与参数逐行出，除外模式随后；
  值逐行出。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-rnc
  缓存进同一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同步。压缩包
  内成员不递归（同既有建模格式口径）。行/
  字数封顶同 DTD（100000 行 /
  16000000 字），文件封顶 64MiB，解码走
  decode_local_text（BOM → utf-8 →
  gb18030，中文旧文件常见 GBK）。
- **没有可抽文字不认**：空文件、只有注释、
  只有命名空间或包含声明、没有开始或命名
  定义的文本整份拒绝，调用方按空包承接。

## 验证

新增守卫（开始/定义/元素、选择/数据/值、名
类除外与组合器、包含/分段/语法/合并赋值、文
档注解与带类型值、GBK 编码、坏形拒绝、文件
夹位置与去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地址与大写
后缀）。目标与相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量分片结果见提交
信息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
