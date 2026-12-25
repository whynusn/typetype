# ADR-1004: ASN.1 .asn/.asn1 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> ASN.1 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 两个后缀。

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
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）
与 YANG 数据建模（ADR-1003），唯 ASN.1
.asn/.asn1 全路不认——协议模块定义文件只能
在文本编辑器里逐行看。格式事实：.asn/.asn1
是 ASN.1 抽象语法记法（ITU-T X.680）模块
（模块头与 OID、IMPORTS/EXPORTS、类型/值/
对象类赋值，SEQUENCE/SET/CHOICE 成员、
ENUMERATED 枚举与 -- 注释是人写的说明）。
手写有界扫描，零新依赖，不跟随 IMPORTS、
不联网拉取。

## 决策

- **认的形**：.asn 与 .asn1 后缀（大小写两
  形，判定一律 name.lower().endswith）。
  有界解析：模块头（模块名、可选 OID 花括
  号、DEFINITIONS、可选 EXPLICIT/IMPLICIT/
  AUTOMATIC TAGS、可选 EXTENSIBILITY
  IMPLIED、::= BEGIN）必须完整；体内只认
  EXPORTS/IMPORTS（分号收尾，IMPORTS 须有
  FROM 来源模块）与赋值（左值至多 6 个
  token 内出现 ::=，右值按括号深度与下一条
  赋值边界切分）；至少一条赋值。语法损坏
  （括号不配平、字符串未终止、缺 BEGIN/
  END、顶层多余内容、非赋值语句）整份拒
  绝，不按后缀猜。嵌套深度封顶 50。
- **正文口径**：模块、对象标识、标签方式、
  扩展性、导出、导入（只出名字与来源模块
  不跟随）各一行；每条赋值一行（类型定义/
  值/对象标识/对象类 + 名字 + 类型或标量
  值）；SEQUENCE/SET 成员、CHOICE 备选、
  ENUMERATED 枚举、INTEGER 命名值、对象类
  字段、COMPONENTS OF 与扩展标记按文档序
  扁平逐行，OPTIONAL/DEFAULT 译为可选/默
  认；-- 注释逐行出，字符串双写引号转义展
  开。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  asn1 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 YANG（100000 行 /
  16000000 字），文件封顶 64MiB，解码走
  decode_local_text（BOM → utf-8 →
  gb18030，中文旧文件常见 GBK）。
- **没有可抽文字不认**：空文件、只有注释、
  只有模块头（无赋值）的文本整份拒绝，调用
  方按空包承接。

## 验证

新增守卫（模块/SEQUENCE/枚举、.asn1 后缀/
SET/CHOICE、SEQUENCE OF/别名/嵌套、值/
OID/对象类、命名整数/COMPONENTS OF、扩展
性/导出全部、注释与字符串转义、GBK 编码、
坏形拒绝、文件夹位置与去重、包内不递归、
命令行接受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标与相关回
归、ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段无可见
界面变化（过滤器后缀除外），无截图。
