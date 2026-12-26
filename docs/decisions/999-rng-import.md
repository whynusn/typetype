# ADR-999: RELAX NG .rng 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 RELAX
> NG 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）、Avro
（ADR-996）与 XML Schema（ADR-998），唯
RELAX NG .rng 全路不认——模式定义文件只能在
文本编辑器里逐行看。格式事实：.rng 是 XML 形
模式（根 grammar，start/define 命名定义，
element/attribute 名类，group/interleave/
choice/optional/zeroOrMore/oneOrMore/mixed/
list 组合器，data/value 数据约束，
a:documentation 是人写的说明）。XML 解析复用
_parse_outline_xml 有界单点，零新依赖。

## 决策

- **认的形**：.rng 后缀（大小写两形，判定一律
  name.lower().endswith；紧凑形 .rnc 不在此
  列）。有界解析：开始/定义（合并方式附注）、
  元素/属性（名属性或 name/nsName/anyName 名
  类、除外随行、命名空间与属性默认值附注）、
  组合器、文本/空/不允许、数据类型与参数（除
  外随其后展开）、固定值、引用/父引用/外部引
  用、包含（只出文件名，不联网拉取，覆盖定义
  随其后展开）。XML 损坏、根不是 grammar、定
  义缺名、元素/属性无名类、combine 取值非法、
  数据缺 type、参数/固定值为空、未知子元素
  ——整份拒绝，不按后缀猜。节点封顶 100 万、
  嵌套深度封顶 100。
- **正文口径**：a:documentation 正文逐行出；
  默认命名空间作段头，开始/定义逐行出，元素/
  属性逐行出「元素 名」（任意名/命名空间名类
  与除外随行、默认值附行尾），组合器与文本/
  空/不允许逐行出，数据类型与参数、固定值、
  引用逐行出。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、
  文本对话框过滤器、文件夹内成员都认；抽成单个
  纯文本 .txt 进 typetype-import-rng 缓存进同
  一文本预览队列。命令行至多 20 个、坏文件明说
  退出 2、usage 同步。压缩包内成员不递归（同既
  有建模格式口径）。行/字数封顶同 XML Schema
  （100000 行 / 16000000 字），文件封顶
  64MiB，编码声明 expat 不认识（如 GBK）时回
  落网页解码单点，ENTITY 声明拒绝防实体膨胀。
- **没有可抽文字不认**：空文件、根不是
  grammar、只有包含没有命名定义、没有可抽文
  字的文本整份拒绝，调用方按空包承接。

## 验证

新增守卫（开始/定义与元素、选择/数据类型与固
定值、名类与除外、包含/父引用/外部引用、列表
与一或多、GBK 编码声明、坏形拒绝、文件夹位
置与去重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交信息。
本阶段无可见界面变化（过滤器后缀除外），无截图。
