# ADR-1006: XSLT .xsl/.xslt 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> XSLT 展开 + cli_args/bridge 承接面。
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
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG 数据建模（ADR-1003）、ASN.1
（ADR-1004）与 WSDL（ADR-1005），唯 XSLT
.xsl/.xslt 全路不认——样式表只能在文本编辑
器里逐行看。格式事实：.xsl/.xslt 是 XSLT
样式表（根 stylesheet/transform，3.0 另有
package；template 是模板、param/variable
是参数变量、字面结果元素与 xsl:text 是人写
的输出文字）。有界 XML 扫描，零新依赖，不
跟随 import/include、不联网拉取。

## 决策

- **认的形**：.xsl/.xslt 后缀（大小写两形，
  判定一律 name.lower().endswith）。根必须
  是 stylesheet/transform/package 且命名
  空间是 XSLT 命名空间或无命名空间、带
  version；简式样式表（字面根带
  xsl:version）按字面正文抽。模板或函数至
  少一条，模板既无 match 又无 name、指令
  必填属性缺失（value-of 无 select、
  call-template 无 name、import/include
  无 href、key 缺 match/use、choose 无
  when 等）、未知 XSLT 顶层元素/指令、语
  法损坏整份拒绝，不按后缀猜。节点/深度封
  顶同既有 XML 导入。
- **正文口径**：版本作首行，导入/包含只出
  文件名不跟随，输出方式、参数/变量（名与
  select 或正文）、键、属性集、十进制格
  式、命名空间别名、空白保留/去除、函数/
  累加器/模式声明按文档序逐行；模板头
  （match/名称/模式/优先级）与模板体内的
  字面文字、取值/应用模板/调用模板/逐个/
  分组/条件/选择/排序/消息/注释等指令逐
  行出，字面结果元素只出其文字不进标签
  名；顶层外来元素（数据岛/说明）出其文
  字。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  xslt 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 WSDL（100000 行 /
  16000000 字），文件封顶 64MiB，XML 走
  _parse_outline_xml 有界单点（ENTITY 声明
  拒绝、GBK 编码声明回落）。
- **没有可抽文字不认**：空文件、只有外来元
  素说明、没有模板或函数的文本整份拒绝，
  调用方按空包承接。

## 验证

新增守卫（1.0 全形模板/参数/键/条件选择、
2.0 函数与分组、简式样式表、GBK 编码、坏
形拒绝、文件夹位置与去重、包内不递归、命
令行接受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标与相关
回归、ruff check/format、ADR 索引/分层/
动态执行与全量分片结果见提交信息。本阶段
无可见界面变化（过滤器后缀除外），无截图。
