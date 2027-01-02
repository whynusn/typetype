# ADR-995: FlatBuffers .fbs 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 FlatBuffers
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle RDF
（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）与 Cap'n Proto
（ADR-994），唯 FlatBuffers .fbs 全路不认——模式
定义文件只能在文本编辑器里逐行看。格式事实：
include/namespace 与 table/struct/enum/union/
rpc_service 定义同文件混排，字段带类型/默认值/
括号属性，root_type 与文件扩展名/标识收尾，注释
（// 与 ///）写在定义与字段之前。有界手写解析
零新依赖。

## 决策

- **认的形**：.fbs 后缀（大小写两形，判定一律
  name.lower().endswith）。自有分词器（名字含中文、
  字符串转义、数字、// 行注释正文）+ 有界解析：
  include 导入、namespace 命名空间、attribute
  属性声明、table/struct 定义与字段（向量类型
  [T]、定长数组 [T:N]、限定类型、标量/枚举默认值、
  括号属性）、enum 基础类型与值、union 成员
  （可带别名类型与值）、rpc_service 方法参数/返回
  与属性、root_type、file_extension、
  file_identifier。花括号不平衡、尾随多余词元、
  字段缺冒号、空枚举/联合体、未闭合字符串——整份
  拒绝，不按后缀猜。词元封顶 100 万。
- **正文口径**：注释正文逐行出；导入/命名空间/
  属性声明/根类型/文件扩展名/文件标识逐行出，
  表/结构体/枚举/联合体/服务作段头，字段逐行出
  「字段名 类型」（默认值、括号属性附行尾），
  枚举值与联合体成员逐行出「名称 值」，方法出
  「方法 名称 参数 返回 结果」。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、文本
  对话框过滤器、文件夹内成员都认；抽成单个纯文本
  .txt 进 typetype-import-fbs 缓存进同一文本预览
  队列。命令行至多 20 个、坏文件明说退出 2、usage
  同步。压缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 Cap'n Proto（100000 行 /
  16000000 字），文件封顶 64MiB，编码走
  decode_local_text 本地文本单点（GBK/UTF-16
  可救）。
- **没有可抽文字不认**：空文件、只有注释、只有
  include/namespace/root_type 没有定义的文本整份
  拒绝，调用方按空包承接。

## 验证

新增 12 则守卫（表与字段、结构体与定长数组、枚举
与联合体、服务与文件标记、默认值与段头属性、GBK
编码、坏形拒绝、文件夹位置与去重、包内不递归、
命令行接受/坏文件/封顶、对话框过滤器与展开、
桥接导入地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全量分片
结果见提交信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
