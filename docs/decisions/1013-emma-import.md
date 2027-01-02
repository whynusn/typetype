# ADR-1013: EMMA 多模态标注 .emma 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> EMMA 展开 + cli_args/bridge 承接面。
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
（ADR-1008）、SCXML 状态图（ADR-1009）、
VoiceXML 语音应用（ADR-1010）、SRGS
语法（ADR-1011）与 SSML 语音合成
（ADR-1012），唯 EMMA 多模态标注
.emma 全路不认——语音/手势解释只能在
文本编辑器里逐行看。格式事实：.emma
是 W3C EMMA（Extensible MultiModal
Annotation）标注（emma 根带 version，
interpretation 是解释，one-of 是择
一，group/sequence 是分组/序列，
literal 是字面输入，info 是信息，
model 是模型，应用语义在外来命名空
间）。有界 XML 扫描，零新依赖，不跟
随外部 signal/grammar-ref/ref-uri、
不联网拉取、不运行多模态解释引擎。

## 决策

- **认的形**：.emma 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对、缺 version、
  confidence 不是 0..1 数字、medium
  不是 acoustic/visual/tactile、布尔
  标注（no-input/discard/verbal）不
  对、容器（解释/择一/分组/序列/信息）
  为空、字面为空或混入 EMMA 子元素、未
  知 EMMA 元素、语法损坏整份拒绝，不
  按后缀猜。
- **正文口径**：根声明（版本/语言）作首
  行；解释、择一、分组、序列、信息、模
  型逐行并带置信度/模式/媒介/语言/起
  止/时长/时刻/来源/处理/词元/函数/无
  输入等标注，字面与应用语义文字逐
  行。外部 signal/grammar-ref/ref-uri
  只出文件名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  emma 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有建模格式口
  径）。行/字数封顶同 SSML（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有解释内容不认**：只有根声明、模型
  或空容器、没有字面/应用语义/直接文字
  的文档整份拒绝，调用方按空包承接。

## 验证

新增守卫（解释/择一/字面、分组/序列/
信息/模型/无命名空间、无输入/直接文
字、GBK 编码、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地
址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除外），无截图。
