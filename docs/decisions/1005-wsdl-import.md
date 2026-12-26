# ADR-1005: WSDL .wsdl 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> WSDL 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle
RDF（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG 数据建模（ADR-1003）与 ASN.1
（ADR-1004），唯 WSDL .wsdl 全路不认——服务
描述文件只能在文本编辑器里逐行看。格式事实：
.wsdl 是 Web 服务描述语言文档（1.1 根
definitions：types/message/portType/
binding/service；2.0 根 description：
types/interface/binding/service，
documentation 是人写的说明）。有界 XML 扫描，
零新依赖，不跟随 import/include、不联网拉取。

## 决策

- **认的形**：.wsdl 后缀（大小写两形，判定
  一律 name.lower().endswith）。根必须是
  definitions（1.1）或 description（2.0），
  命名空间须是 WSDL 命名空间或无命名空间；
  命名定义（message/portType/interface/
  binding/service 与内嵌 schema 命名类型）
  至少一条，缺名、引用缺失（part 无
  element/type、操作输入输出无
  message/element、binding 无 type/
  interface、port/endpoint 无 binding）、
  未知 WSDL 子元素、语法损坏整份拒绝，不按
  后缀猜。节点/深度封顶同既有 XML 导入。
- **正文口径**：documentation 正文逐行出，
  服务描述名与目标命名空间作首行，导入/包含
  只出命名空间与文件名不跟随，types 内嵌
  schema 的命名元素/属性/复杂/简单类型与
  枚举值逐行出，消息与部分、端口类型/接口
  与操作（输入/输出/故障）、绑定与扩展
  （SOAP 绑定方式/动作/正文/头部、HTTP 方法
  与路径）、服务与端口/端点及地址按文档序
  逐行；未知扩展元素（策略/厂商）不进正文，
  其 documentation 照出。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  wsdl 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 ASN.1（100000 行 /
  16000000 字），文件封顶 64MiB，XML 走
  _parse_outline_xml 有界单点（ENTITY 声明
  拒绝、GBK 编码声明回落）。
- **没有可抽文字不认**：空文件、只有
  documentation、没有命名定义的文本整份拒
  绝，调用方按空包承接。

## 验证

新增守卫（1.1 全形消息/端口类型/绑定/服务、
2.0 接口/端点、故障/头部/HTTP 绑定、GBK 编
码、坏形拒绝、文件夹位置与去重、包内不递
归、命令行接受/坏文件/封顶、对话框过滤器
与展开、桥接导入地址与大写后缀）。目标与相
关回归、ruff check/format、ADR 索引/分层/
动态执行与全量分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除外），无截图。
