# ADR-1118: Citrus .citrus 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Citrus 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

解析器生成器族已认 ANTLR .g4
（ADR-1079）、JavaCC .jj
（ADR-1093）、CUP .cup
（ADR-1094）、JFlex .flex/.jflex
（ADR-1095）、Bison .y/.ypp
（ADR-1096）、Flex .l/.lex
（ADR-1097）、Menhir .mly
（ADR-1101）、ocamllex .mll
（ADR-1102）、Rascal .rsc
（ADR-1109）、Alex .x
（ADR-1110）、JJTree .jjt
（ADR-1111）、Lezer .grammar
（ADR-1112）、Lemon .lemon
（ADR-1113）、Pegen .gram
（ADR-1114）、Marpa .slif
（ADR-1115）、Pegex .pgx
（ADR-1116）、Treetop .treetop
（ADR-1117）等，唯 Ruby 的
Citrus PEG 文法 .citrus
全路不认：拖放/粘贴/命令
行/转发、文本对话框、文
件夹成员都不收，Citrus
文法文件只能当未知文件丢
弃。Citrus 的形态（require
引用、多个 grammar、root
根规则、选择 |、通用量词
N*M、but 谓词 ~、正则原
子、反引号不分大小写串、
super、模块/代码块扩展）
和既有各族都不同，不能靠
其他口径冒充；.citrus 是
区分 Citrus 文法的独立后
缀。

## 决策

新增 Citrus 展开（与 Treetop
同口径）：严格解析
.citrus 文法，抽成单个纯
文本 .txt 进
typetype-import-citrus
缓存，首行「Citrus 文法
文件名」，逐件带类别标签
渲染：

- 文件由 require 引用（引
  号路径，不许重复）与至
  少一个 grammar 常量名
  （可带 :: 命名空间链，
  不许重复）组成，其后不
  许再有其他内容；
- 文法体是 include 常量名
  （不许重复）、root 根规
  则名（至多一个）、rule
  名字 表达式 end（至少一
  条）的序列，以 end 收
  尾；规则名
  [a-zA-Z][a-zA-Z0-9_-]*、
  同文法内不许重复（跨文
  法同名放行，super 靠
  它），保留字
  （grammar/rule/end/
  include/root/require/
  super）不许作规则名、标
  签或根规则名；
- 表达式：选择（| 分隔分
  支，分支不许为空）与并
  置序列；条目可带标签
  （名字:，冒号紧贴）、前
  缀断言（& 正断言、! 负
  断言、~ but 谓词）、量
  词 ?/+ 与通用形 N*M
  （N/M 可省、至多一个、
  上下限须正序）、扩展
  （<常量> 模块扩展或
  { ... } 代码块，花括号
  配平、串与 # 注释内不
  计，只标「（代码）」不
  渲染正文，空块拒绝；至
  多一个扩展）；
- 原子：字符串 '...' /
  "..." / `...`（反引号不
  分大小写，非空、含转
  义、不许裸换行）、正则
  /.../（可带 Ruby 标志、
  非空、类内 / 不算结
  尾）、字符类 [...]（^
  取反、转义、首位 ] 字
  面、[:alpha:] POSIX
  类、简单区间须正序）、.
  任意字符、规则引用、
  super 或括号组；# 注
  释。

只渲染不验证引用目标存
在、不执行解析与代码块；
未知形态、空表达式/分支/
组、未闭合整份拒绝；不调
外部工具。编码走
decode_local_text 单点；
文件封顶 64MiB，行/字数
封顶同 Treetop。

承接面与 Treetop 同口径：顶
层拖放/粘贴/命令行/转发、
文本对话框过滤器（*.citrus
在 *.treetop 后）、文件夹
成员都认；命令行至多 20
个、坏文件明说退出 2、
kind="citrus" 标签
「Citrus」，usage 同步；
压缩包内成员不递归。过滤
器断言串同步更新 155 个既
有测试文件。

## 验证

新增 10 则守卫（官方
Addition 示例、完整形态含
require/root/include/标
签/三种断言/通用量词/正
则/反引号串/模块与代码块
扩展/super/连字符规则
名、最小文法、GBK、坏形
态整份拒绝、文件夹位置/
坏文件跳过/去重、压缩包
内不递归、命令行接受/坏
文件/上限、文本对话框展
开与过滤器、大写后缀）。
目标测试、ruff
check/format、ADR 索引/
分层/动态执行门禁与全量
测试结果见提交信息。无界
面变化（过滤器后缀除
外），无截图。
