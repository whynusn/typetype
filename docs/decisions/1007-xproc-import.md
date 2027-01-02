# ADR-1007: XProc .xpl 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> XProc 展开 + cli_args/bridge 承接面。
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
（ADR-1004）、WSDL（ADR-1005）与 XSLT
（ADR-1006），唯 XProc .xpl 全路不认——
XML 管道只能在文本编辑器里逐行看。格式事
实：.xpl 是 XProc 管道（根 declare-step/
pipeline/library，input/output 是端口、
option/variable 是选项变量、步骤按文档序
串成流水线，documentation 是人写的说
明）。有界 XML 扫描，零新依赖，不跟随
import、不联网拉取、不执行管道。

## 决策

- **认的形**：.xpl 后缀（大小写两形，判定
  一律 name.lower().endswith）。根必须是
  declare-step/pipeline/library 且命名空间
  是 XProc 命名空间或无命名空间；
  pipeline/library 必须带 version，
  declare-step 必须带 version 或 type。步
  骤至少一条；端口缺 port、选项/变量缺
  name、import 缺 href、when/if 缺 test、
  viewport 缺 match、choose 无 when、try
  无 catch/finally、未知 p: 元素、语法损坏
  整份拒绝，不按后缀猜。节点/深度封顶同既
  有 XML 导入。
- **正文口径**：声明（类型/名称/版本）作首
  行，说明逐行，导入/导入函数只出文件名不
  跟随，输入/输出端口、选项/变量按文档序
  逐行；步骤逐行（内置步出中文名、自定义
  步出本地名，名与 href 只出文件名、match/
  test/method 等关键属性随行），输入/选项/
  参数绑定、管道连接、文档/内联/空/数据、
  日志逐行；选择/当/否则、逐个/迭代源、视
  口、分组、条件、尝试/捕获/最后等复合步
  逐行展开；顶层外来元素（说明数据岛）出
  其文字。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  xproc 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 XSLT（100000 行 /
  16000000 字），文件封顶 64MiB，XML 走
  _parse_outline_xml 有界单点（ENTITY 声明
  拒绝、GBK 编码声明回落）。
- **没有可抽文字不认**：空文件、只有说明、
  没有步骤的文本整份拒绝，调用方按空包承
  接。

## 验证

新增守卫（3.0 声明/端口/选项/步骤/选择、
1.0 pipeline 管道连接/内联/自定义步/尝
试捕获、管道库嵌套声明与外来说明、GBK
编码、坏形拒绝、文件夹位置与去重、包内不
递归、命令行接受/坏文件/封顶、对话框过
滤器与展开、桥接导入地址与大写后缀）。目
标与相关回归、ruff check/format、ADR 索
引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
