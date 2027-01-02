# ADR-1001: DTD .dtd 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> DTD 展开 + cli_args/bridge 承接面。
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
（ADR-996）、XML Schema（ADR-998）、RELAX
NG（ADR-999）与 Schematron（ADR-1000），唯
DTD .dtd 全路不认——元素与属性定义只能在文
本编辑器里逐行看。格式事实：.dtd 是 XML 的
文档类型定义外部子集（ELEMENT 元素内容模
型、ATTLIST 属性类型与默认值、ENTITY 实
体、NOTATION 记法，注释是人写的说明，条
件段 INCLUDE/IGNORE 选声明集）。手写有界
扫描，零新依赖，不展开参数实体、不联网拉取
外部实体。

## 决策

- **认的形**：.dtd 后缀（大小写两形，判定一
  律 name.lower().endswith）。有界解析：注
  释说明、元素（EMPTY/ANY/内容模型，括号
  配平、模型词只认元素名/#PCDATA/参数实体
  引用）、属性（类型只认 CDATA/ID/IDREF/
  IDREFS/ENTITY/ENTITIES/NMTOKEN/
  NMTOKENS/NOTATION 枚举/枚举，默认值只
  认 #REQUIRED/#IMPLIED/#FIXED 字面量/字
  面量）、实体与参数实体（内部值逐字出）、
  外部实体与记法（公共标识逐字出、系统标
  识只出文件名，记法 SYSTEM 标识逐字出）、
  参数实体引用逐行出，INCLUDE 段内声明照
  抽、IGNORE 段整段跳过、处理指令跳过。声
  明损坏、未知声明、裸文本、内容模型不配
  平、属性类型/默认值不认——整份拒绝，不
  按后缀猜。条件段嵌套深度封顶 20。
- **正文口径**：注释正文逐行出；元素逐行出
  「元素 名 内容模型」，属性逐行出「属性
  元素.属性 类型 默认值」，实体/参数实体/
  外部实体/记法/引用逐行出。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-dtd
  缓存进同一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同步。压缩包
  内成员不递归（同既有建模格式口径）。行/
  字数封顶同 Schematron（100000 行 /
  16000000 字），文件封顶 64MiB，解码走
  decode_local_text（BOM → utf-8 →
  gb18030，中文旧文件常见 GBK）。
- **没有可抽文字不认**：空文件、只有注释没
  有声明、没有可抽文字的文本整份拒绝，调
  用方按空包承接。

## 验证

新增守卫（元素与属性、实体/参数实体/记
法、公共标识与属性种类、条件段/处理指令/
参数实体引用、GBK 编码、坏形拒绝、文件夹
位置与去重、包内不递归、命令行接受/坏文
件/封顶、对话框过滤器与展开、桥接导入地
址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
