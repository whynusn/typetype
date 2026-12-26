# ADR-1011: SRGS 语法 .grxml 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SRGS 语法展开 + cli_args/bridge 承接面。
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
（ADR-1008）、SCXML 状态图（ADR-1009）与
VoiceXML 语音应用（ADR-1010），唯 SRGS
XML 形语法 .grxml 全路不认——语音识别语
法只能在文本编辑器里逐行看。格式事实：
.grxml 是 W3C SRGS（Speech Recognition
Grammar Specification）XML 形（grammar
根带 version，rule 是规则，one-of/item
是择一与项，ruleref 是规则引用，token
是词，tag 是语义标签，example 是例句，
lexicon 是发音词典）。有界 XML 扫描，零
新依赖，不跟随外部 uri、不联网拉取、不
运行语音识别引擎。

## 决策

- **认的形**：.grxml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对、缺 version、mode 不
  是 voice/dtmf、没有规则、规则缺 id 或
  id 重复、根规则指向不存在的规则、
  scope 不是 public/private、规则没有
  展开内容（只有标签或例句不算）、
  one-of 没有 item 或混入非 item 子元
  素、item 空（只有标签不算）、repeat
  形不对、repeat-prob/weight 不是数、
  ruleref 无 uri 无 special 或 special
  不是 NULL/VOID/GARBAGE、词/标签/例
  为空、词典缺 uri、元信息缺
  name/content、未知 SRGS 元素、语法损
  坏整份拒绝，不按后缀猜。
- **正文口径**：根声明（版本/模式/根规
  则/语言/标签格式/基址）作首行；规则
  （id/作用域）逐行，择一、项（重复/重
  复概率/权重）逐行，展开文字逐行，引
  用规则、词、标签、例、词典、元信息逐
  行；外来元素（如 metadata 内）出文
  字。外部 uri 只出文件名不跟随，片段引
  用（#规则）原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  grxml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有建模格式口
  径）。行/字数封顶同 VoiceXML（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有可抽文字不认**：只有根声明与元信
  息、没有规则的文档整份拒绝，调用方按
  空包承接。

## 验证

新增守卫（规则/择一/引用/例句、按键语
法/嵌套项/外部引用/外来说明/无命名空
间、基址/根标签/词语言、GBK 编码、坏形
拒绝、文件夹位置与去重、包内不递归、命
令行接受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标与相
关回归、ruff check/format、ADR 索引/分
层/动态执行与全量分片结果见提交信息。本
阶段无可见界面变化（过滤器后缀除外），
无截图。
