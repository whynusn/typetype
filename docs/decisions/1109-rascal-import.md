# ADR-1109: Rascal .rsc 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Rascal 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

解析器生成器族已认 ANTLR .g4
（ADR-1079）、JavaCC .jj
（ADR-1093）、CUP .cup
（ADR-1094）、Bison .y/.ypp
（ADR-1096）、Menhir .mly
（ADR-1101）、Jison .jison
（ADR-1103）、Coco/R .atg
（ADR-1104）、SableCC
.sablecc（ADR-1105）、
LALRPOP .lalrpop
（ADR-1106）、BNFC .cf
（ADR-1107）、SDF3 .sdf3
（ADR-1108）等，唯 Rascal
语言工作台的文法模块 .rsc
全路不认：拖放/粘贴/命令
行/转发、文本对话框、文件
夹成员都不收，文法文件只
能当未知文件丢弃。

## 决策

新增 Rascal 展开（与 SDF3
同口径）：严格解析 .rsc
文法模块，抽成单个纯文本
.txt 进
typetype-import-rascal 缓
存，首行「Rascal 语法 文
件名」，逐件带类别标签渲
染：

- module 模块（须在首、至
  多一处，路径以 :: 分隔，
  以 ; 结尾）；
- import/extend 导入（路
  径不许重复）；
- [start] syntax/lexical/
  layout/keyword 定义：名
  字不许重复，备选以 | 或
  优先级 > 分隔，备选可带
  left/right/assoc/
  non-assoc 结合性（可包
  (…) 分组）与小写标签；
- 符号认非终结符、字符串
  字面量、字符类 [...]（含
  类差集）、{符号 分隔}*
  列表、(…) 分组、?/*/+ 
  后缀、!>>/!<< 跟随限制
  与 \ 关键词排除；声明前
  的 @标签 只渲染不执行。

无 import/extend 时引用名
字须已定义，有导入时未定
义引用可来自导入模块、不
硬拒。函数/data 等非文法
声明、未知形态与未闭合整
份拒绝。顶层四路+对话框
过滤器（*.rsc 在 *.sdf3
后）+文件夹全认，命令行至
多 20 个、坏文件明说退出
2、kind="rascal" 标签
「Rascal」，包内不递归。

## 后果

- 正面：Rascal 文法模块可
  直接当打字文本导入，与
  其他解析器生成器规格同
  一队列、同一缓存口径。
- 代价：过滤器断言串同步
  更新既有测试文件；解析
  为严格子集，非文法声明
  整份拒绝而非部分抽取。
- 无界面变化（过滤器后缀
  除外），无截图。
