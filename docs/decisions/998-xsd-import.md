# ADR-998: XML Schema .xsd 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 XML
> Schema 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle RDF
（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）、FlatBuffers（ADR-995）与 Avro
（ADR-996），唯 XML Schema .xsd 全路不认——模式
定义文件只能在文本编辑器里逐行看。格式事实：
.xsd 是 XML 形模式（根 schema，element/
complexType/simpleType/attribute/group/
attributeGroup 命名定义，sequence/choice/all
组合器，restriction 约束面，annotation/
documentation 是人写的说明）。XML 解析复用
_parse_outline_xml 有界单点，零新依赖。

## 决策

- **认的形**：.xsd 后缀（大小写两形，判定一律
  name.lower().endswith；.xml 仍是通用 XML 口径
  不在此列）。有界解析：元素/属性（引用/类型/
  替代组/默认/固定/出现次数/可空/抽象/必填，匿
  名嵌套类型随其后展开）、复杂/简单类型（抽象/
  混合/终结）、组合器、模型组/属性组、任意元素/
  属性、扩展/限制基类型与约束面（枚举值/模式/
  长度/范围）、列表/联合、导入/包含/重定义/覆盖
  （只出命名空间与文件名，不联网拉取）、记号、
  键/唯一/键引用（选择器/字段路径）、断言/备选。
  XML 损坏、根不是 schema、定义缺名、属性 use
  取值非法、约束面缺 value、未知子元素——整份
  拒绝，不按后缀猜。节点封顶 100 万、嵌套深度
  封顶 100。
- **正文口径**：documentation 正文逐行出；目标
  命名空间作段头，元素/属性逐行出「元素 名 类
  型」（引用/默认/固定/出现/可空/抽象/必填附行
  尾），复杂/简单类型作段头，组合器与约束面逐
  行出，键出选择器与字段路径。appinfo 机器字段
  不进正文。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、
  文本对话框过滤器、文件夹内成员都认；抽成单个
  纯文本 .txt 进 typetype-import-xsd 缓存进同
  一文本预览队列。命令行至多 20 个、坏文件明说
  退出 2、usage 同步。压缩包内成员不递归（同既
  有建模格式口径）。行/字数封顶同 Avro
  （100000 行 / 16000000 字），文件封顶 64MiB，
  编码声明 expat 不认识（如 GBK）时回落网页解
  码单点，ENTITY 声明拒绝防实体膨胀。
- **没有可抽文字不认**：空文件、根不是 schema、
  只有导入/包含没有命名定义、没有可抽文字的文
  本整份拒绝，调用方按空包承接。

## 验证

新增守卫（元素与复杂类型、简单类型约束面与联
合/列表、匿名嵌套与选择、属性组/导入/键、扩展
与抽象、GBK 编码声明、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接受/坏文件/封顶、对
话框过滤器与展开、桥接导入地址与大写后缀）。
目标与相关回归、ruff check/format、ADR 索引/
分层/动态执行与全量分片结果见提交信息。本阶段
无可见界面变化（过滤器后缀除外），无截图。
