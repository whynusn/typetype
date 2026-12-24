# ADR-996: Avro .avsc/.avpr 导入

> 日期：2026-12-25 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增 Avro
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，文本对话框过滤器加两个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、Turtle RDF
（ADR-986）、JSON-LD（ADR-987）、N-Triples/
N-Quads（ADR-988）、TriG（ADR-989）、SPARQL
（ADR-990）、GraphQL（ADR-991）、Protobuf
（ADR-992）、Thrift（ADR-993）、Cap'n Proto
（ADR-994）与 FlatBuffers（ADR-995），唯 Avro
.avsc/.avpr 全路不认——模式与协议定义文件只能在
文本编辑器里逐行看。格式事实：.avsc 是 JSON 形
模式（record/enum/fixed 命名类型、array/map/
union 复合类型、字段带 doc/default/order/
aliases、logicalType 标注语义类型），.avpr 是
JSON 形协议（protocol/types/messages）。JSON
解析复用 bounded_json_loads 有界单点，零新依赖。

## 决策

- **认的形**：.avsc/.avpr 后缀（大小写两形，判定
  一律 name.lower().endswith；.json 仍是快照口径
  不在此列）。有界解析：record 字段（嵌套命名类
  型随字段之后展开）、enum 符号与默认值、fixed
  大小、array/map/union 类型串、logicalType 附
  注、协议 types 与 messages（参数/返回/错误/
  单向）。JSON 损坏、字段缺 name/type、枚举符号
  为空、fixed 大小非正整数、order 取值非法、根
  不是模式/协议形——整份拒绝，不按后缀猜。节点
  封顶 100 万、嵌套深度封顶 100。
- **正文口径**：doc 正文逐行出；记录/枚举/定长/
  协议作段头（命名空间/别名/默认值附注），字段
  逐行出「字段名 类型」（默认值/顺序/别名附行
  尾），枚举符号逐行出，消息出「消息 名称 参数
  返回 结果」。
- **承接面**：顶层拖放/粘贴/命令行/单实例转发、
  文本对话框过滤器、文件夹内成员都认；抽成单个
  纯文本 .txt 进 typetype-import-avro 缓存进同
  一文本预览队列。命令行至多 20 个、坏文件明说
  退出 2、usage 同步。压缩包内成员不递归（同既
  有建模格式口径）。行/字数封顶同 FlatBuffers
  （100000 行 / 16000000 字），文件封顶 64MiB，
  编码走 decode_local_text 本地文本单点（GBK/
  UTF-16 可救）。
- **没有可抽文字不认**：空文件、纯基本类型、只有
  协议头没有类型/消息、没有命名定义的文本整份
  拒绝，调用方按空包承接。

## 验证

新增守卫（记录与字段、嵌套命名类型与复合类型、
枚举与定长、协议消息、默认值与逻辑类型、GBK
编码、坏形拒绝、文件夹位置与去重、包内不递归、
命令行接受/坏文件/封顶、对话框过滤器与展开、
桥接导入地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全量分片
结果见提交信息。本阶段无可见界面变化（过滤器后
缀除外），无截图。
