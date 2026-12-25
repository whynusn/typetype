# ADR-1003: YANG 数据建模 .yang 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> YANG 展开 + cli_args/bridge 承接面。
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
XML 形（ADR-999）、Schematron（ADR-1000）、
DTD（ADR-1001）与 RELAX NG 紧凑语法
（ADR-1002），唯 YANG 数据建模 .yang 全路不
认——模块定义文件只能在文本编辑器里逐行看。
格式事实：.yang 是 YANG 数据建模语言
（RFC 7950）模块（module/submodule 头、
namespace/prefix、import/include 与
container/list/leaf/typedef/rpc 等定义语
句，description 与 //、/* */ 注释是人写的
说明）。手写有界递归下降扫描，零新依赖，不
跟随 import/include、不联网拉取。

## 决策

- **认的形**：.yang 后缀（大小写两形，判定
  一律 name.lower().endswith）。有界解析：
  语句语法 keyword [argument]（; 或 { 子
  语句 }），argument 为标识符/带前缀名/数
  字/日期/路径等单个 token，或单/双引号字
  符串（支持 + 拼接、双引号转义）；顶层必
  须是且仅一个 module 或 submodule，
  module 须有 namespace 与 prefix 子语
  句，submodule 须有 belongs-to，且至少
  一个定义类子语句（typedef/grouping/
  container/list/leaf/leaf-list/choice/
  rpc/action/notification/feature/
  identity/extension/augment/deviation/
  anydata/anyxml/uses）；关键词取 RFC
  7950 全集，未知无前缀关键字拒绝，带前缀
  扩展语句（prefix:name）允许逐行出；
  input/output 不带 argument、其余关键
  字必须带。语法损坏（括号不配平、缺分号/
  花括号、字符串或注释未终止、顶层多余内
  容、嵌套 module）整份拒绝，不按后缀猜。
  嵌套深度封顶 50。
- **正文口径**：每语句一行「中文标签 +
  argument」（模块/子模块/命名空间/前缀/
  组织/联系/说明/参考/修订/导入/包含/类型
  定义/分组/容器/列表/叶/叶列表/选择/情形/
  类型/枚举/位/键/默认/单位/状态/功能/身份/
  扩展/扩充/偏离/远程过程/通知/输入/输出/
  使用/精化/必须/当/模式/范围/长度/路径/基/
  所属等全映射），嵌套按文档序扁平逐行；
  description/organization/contact/
  reference/error-message 出其文本；
  // 与 /* */ 注释逐行出；import/include
  只出模块名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  yang 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 RNC（100000 行 /
  16000000 字），文件封顶 64MiB，解码走
  decode_local_text（BOM → utf-8 →
  gb18030，中文旧文件常见 GBK）。
- **没有可抽文字不认**：空文件、只有注释、
  只有头部元数据（无定义类子语句）的文本
  整份拒绝，调用方按空包承接。

## 验证

新增守卫（模块/容器/叶、类型定义/枚举/位、
列表/键/选择/情形、远程过程/输入/输出/通
知、导入/分组/扩充/偏离/扩展语句、子模块/
所属、字符串拼接与注释、GBK 编码、坏形拒
绝、文件夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展开、桥接导
入地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变化
（过滤器后缀除外），无截图。
