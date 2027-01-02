# ADR-1107: BNFC .cf 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> BNFC 展开 + cli_args/bridge 承接面。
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
（ADR-1106）等，唯 BNFC
（BNF Converter）的 LBNF
文法 .cf 全路不认：拖放/粘
贴/命令行/转发、文本对话
框、文件夹成员都不收，文法
文件只能当未知文件丢弃。

## 决策

新增 BNFC 展开（与 LALRPOP
同口径）：严格解析 .cf，抽
成单个纯文本 .txt 进
typetype-import-bnfc 缓
存，首行「BNFC 文法 文件
名」，逐件带类别标签渲染：

- comment 注释声明（行注释
  一串或块注释两串）；
- entrypoints 入口类别
  （可带 [Cat] 列表类别），
  至多一处；
- separator/terminator
  列表分隔（可 nonempty）；
- coercions 强制层级；
- layout toplevel（至多一
  处）/ layout stop 停用词；
- token / position token
  记号正则：预定义类
  letter/digit/upper/
  lower/char/eps、字符与
  字符串字面量、["…"] 字符
  集、(…) 分组、| 交替、
  - 差集、?/*/+ 后缀；
- define 定义：参数与表达
  式只渲染、不执行；
- 标签规则 Label. Cat ::=
  …（可 internal 内部规
  则、_ 强制标签、[Cat] 列
  表类别、空右部），右部认
  字符串终结符与类别引用。

严格对账：非 _ 标签不许重
复，记号名不许重复、不许与
规则类别撞名，引用类别须已
定义（规则左部、记号或内置
Integer/Double/Char/
String/Ident，尾随数字是
强制层级），同类别
separator/terminator/
coercions 不许重复，
define 名不许重复，未知形
态与未闭合（字符串/字符）
整份拒绝。顶层四路 + 对话
框过滤器（*.cf 在
*.lalrpop 后）+ 文件夹全
认，命令行至多 20 个、坏文
件明说退出 2、kind="bnfc"
标签「BNFC」，包内不递
归。行/字数封顶同 LALRPOP
（100000 行 / 16000000
字），文件封顶 64MiB，编
码走 decode_local_text 单
点（GBK 照收）。

## 验证

新增守卫（演示表达式文法、
完整形态含入口列表/布局/
位置记号/字符集/内部规则/
空右部、最小规则、GBK 编
码、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接
受/坏文件/封顶、对话框过
滤器与展开、桥接导入地址与
大写后缀）。目标与相关回
归、ruff check/format、
ADR 索引/分层/动态执行与
全量分片结果见提交信息。本
阶段无可见界面变化（过滤器
后缀除外），无截图。
