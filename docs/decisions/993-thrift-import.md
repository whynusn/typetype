# ADR-993: Thrift .thrift 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 Thrift
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle RDF
（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）与 Protobuf
（ADR-992），唯 Apache Thrift .thrift 全路不认——
接口定义文件只能在文本编辑器里逐行看。格式事实：
include/namespace 与 typedef/const/enum/struct/
union/exception/service 定义同文件混排，字段带
编号与 required/optional，容器类型 list/set/map
可嵌套，注释（//、#、/* */）写在定义与字段
之前。有界手写解析零新依赖。

## 决策

- **认的形**：.thrift 后缀（大小写两形，判定一律
  name.lower().endswith）。自有分词器（名字含中文、
  字符串转义、数字、三式注释正文）+ 递归下降：
  include/cpp_include/namespace、typedef/const、
  enum/senum、struct/union/exception、service 与
  extends/oneway/throws、字段编号与必填/可选、
  容器类型、默认值（标量/列表/映射）、注解。
  花括号不平衡、尾随多余词元、字段缺编号冒号、
  未闭合字符串/块注释——整份拒绝，不按后缀猜。
  类型/值嵌套封顶 32、词元封顶 100 万。
- **正文口径**：注释正文逐行出；包含/命名空间/
  类型别名/常量逐行出，结构体/联合体/异常/枚举/
  服务作段头，字段逐行出「字段名 类型 编号」
  （必填/可选、默认值、注解字符串附行尾），枚举值
  逐行出「名称 编号」（省略编号按序递增），方法出
  「方法 名称 参数 返回 类型」（单向/抛出标注）。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、文本
  对话框过滤器、文件夹内成员都认；抽成单个纯文本
  .txt 进 typetype-import-thrift 缓存进同一文本预览
  队列。命令行至多 20 个、坏文件明说退出 2、usage
  同步。压缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 Protobuf（100000 行 / 16000000
  字），文件封顶 64MiB，编码走 decode_local_text
  本地文本单点（GBK/UTF-16 可救）。
- **没有可抽文字不认**：空文件、只有注释、只有
  include/namespace 没有定义的文本整份拒绝，调用方
  按空包承接。

## 验证

新增 12 则守卫（结构体与字段、枚举与服务、容器与
默认值、联合体与异常与继承、类型别名与常量、GBK
编码、坏形拒绝、文件夹位置与去重、包内不递归、
命令行接受/坏文件/封顶、对话框过滤器与展开、桥接
导入地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全量分片
结果见提交信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
