# ADR-992: Protobuf .proto 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 Protobuf
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle RDF
（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）与 GraphQL（ADR-991），唯 Protocol
Buffers .proto 全路不认——模式定义文件只能在文本
编辑器里逐行看。格式事实：syntax/package/import/
option 与 message/enum/service/extend 定义同文件
混排，message 内可嵌套 message/enum/oneof/map/
reserved/extensions/group，注释（// 与 /* */）
写在定义与字段之前。有界手写解析零新依赖。

## 决策

- **认的形**：.proto 后缀（大小写两形，判定一律
  name.lower().endswith）。自有分词器（名字含中文、
  字符串转义含十六进制/八进制/Unicode、数字、注释
  正文）+ 递归下降：syntax/edition/package/import/
  option、message/enum/service/extend、oneof、map
  字段、reserved 保留、extensions 扩展范围、proto2
  group 与 required/optional/repeated 标签、rpc 与
  流式请求/响应。花括号不平衡、尾随多余词元、字段
  缺编号、未闭合字符串/块注释——整份拒绝，不按
  后缀猜。嵌套封顶 32、词元封顶 100 万。
- **正文口径**：注释正文逐行出；语法/版本/包/导入/
  选项逐行出，消息/枚举/服务/扩展作段头，字段逐行
  出「字段名 类型 编号」（标签译可选/必填/重复、
  map 类型原样、已弃用/默认值/字符串选项值附行尾），
  单选作段头，保留与扩展范围逐行出，枚举值逐行出
  「名称 编号」，rpc 出「方法 名称 请求 返回 响应」
  （stream 译流式）。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、文本
  对话框过滤器、文件夹内成员都认；抽成单个纯文本
  .txt 进 typetype-import-proto 缓存进同一文本预览
  队列。命令行至多 20 个、坏文件明说退出 2、usage
  同步。压缩包内成员不递归（同既有建模格式口径）。
  行/字数封顶同 GraphQL（100000 行 / 16000000 字），
  文件封顶 64MiB，编码走 decode_local_text 本地
  文本单点（GBK/UTF-16 可救）。
- **没有可抽文字不认**：空文件、只有注释、只有
  syntax/package 没有定义的文本整份拒绝，调用方
  按空包承接。

## 验证

新增 12 则守卫（消息与字段、枚举与服务、oneof 与
map 与保留、嵌套与扩展与组、proto2 标签与默认值、
GBK 编码、坏形拒绝、文件夹位置与去重、包内不
递归、命令行接受/坏文件/封顶、对话框过滤器与
展开、桥接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态执行与全量
分片结果见提交信息。本阶段无可见界面变化（过滤器
后缀除外），无截图。
