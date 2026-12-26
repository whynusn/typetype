# ADR-1020: OBO 本体 .obo 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> OBO 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

本体族已认 OWL RDF/XML
（ADR-985）、Turtle/TriG/
N-Quads、Notation3、RIF、
OWL 函数语法（ADR-1019），
唯 OBO 格式本体 .obo 全路
不认——基因本体等 OBO 文
件只能在文本编辑器里逐段
看 tag。格式事实：.obo 是
OBO 格式本体：format-
version 头（ontology/
import/subsetdef/
synonymtypedef/remark
等）+ [Term]/[Typedef]/
[Instance] 段，段内
id/name/def/synonym/
is_a/relationship/
intersection_of 等
tag: 值行，行尾 ! 注释载
上位术语名。有界行扫描，
零新依赖，不跟随 import、
不联网拉取、不运行推理。

## 决策

- **认的形**：.obo 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  没有 format-version（或非 1.x）、
  没有段、段缺 id 或名称与定义、
  未知段/tag、引号不闭合、id 重复
  整份拒绝，不按后缀猜。
- **正文口径**：本体/导入/备注/子集
  定义先行；每段渲染「术语/关系/实
  例 名（编号）」，定义、同义词（带
  精确/宽泛等范围）、注释、上位
  （是 … 的子类）、关系、交集/并
  集、互不相交、等价、定义域/值
  域、逆关系、交叉引用、已废弃随
  行；版本/日期/作者/命名空间等非
  文本不进正文。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  obo 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有本体格式口
  径）。行/字数封顶同 OWL 本体
  （100000 行 / 16000000 字），文件
  封顶 64MiB，编码走 decode_local_text
  本地文本单点（GBK 回落）。

## 验证

新增守卫（术语/定义/上位/关系、
关系段特性与实例、交集/同义
词范围/废弃、GBK 编码、坏形
拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接
导入地址与大写后缀）。目标与
相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量
分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除
外），无截图。
