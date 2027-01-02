# ADR-1117: Treetop .treetop 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Treetop 展开 + cli_args/bridge 承接面。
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
（ADR-1116）等，唯 Ruby 的
Treetop PEG 文法 .treetop
全路不认：拖放/粘贴/命令
行/转发、文本对话框、文
件夹成员都不收，Treetop
文法文件只能当未知文件丢
弃。Treetop 的形态（可选
module 包裹、grammar 常量
名、include 包含、rule 名
字 表达式 end、选择 / 与并
置序列、标签/前缀断言/量
词/节点类标注/Ruby 代码
块）和既有各族都不同，不
能靠其他口径冒充；
.treetop 是区分 Treetop
文法的独立后缀。

## 决策

新增 Treetop 展开（与 Pegex
同口径）：严格解析
.treetop 文法，抽成单个纯
文本 .txt 进
typetype-import-treetop
缓存，首行「Treetop 文法
文件名」，逐件带类别标签
渲染：

- 文法头：可选 module 常量
  名包裹（单层），内含一
  个 grammar 常量名（常量
  可带 :: 命名空间链）；文
  法体是 include 与 rule
  的序列，以 end 收尾，
  module 包裹再补一个
  end，其后不许再有内容；
- include 常量名包含其他
  文法，不许重复；
- rule 名字 表达式 end：
  至少一条，规则名是小写
  名、不许重复、保留字
  （grammar/module/rule/
  end/include）不许作规
  则名或引用；
- 表达式：选择（/ 分隔分
  支，分支不许为空）与并
  置序列；条目可带标签
  （名字:，标签小写、冒
  号紧贴）、前缀断言（&
  正断言、! 负断言；断言
  不许再带量词/节点类/代
  码块，标签不许与断言同
  现）、量词 ?/*/+（至多
  一个）、节点类标注 <常
  量> 与 Ruby 代码块
  { ... }（花括号配平、串
  与 # 注释内不计，只标
  「（代码）」不渲染正
  文，空块拒绝）；&{ ... }
  / !{ ... } 是语义谓词，
  渲染为 &（谓词）/
  !（谓词）；
- 原子：字符串 '...' /
  "..."（非空、含转义、不
  许裸换行）、字符类
  [...]（^ 取反、转义、首
  位 ] 字面、[:alpha:]
  POSIX 类、简单区间须正
  序）、. 任意字符、规则
  引用（小写名）或括号
  组；# 注释。

只渲染不验证引用目标存
在、不执行解析与代码块；
未知形态、空表达式/分支/
组、未闭合整份拒绝；不调
外部工具。编码走
decode_local_text 单点；
文件封顶 64MiB，行/字数
封顶同 Pegex。

承接面与 Pegex 同口径：顶
层拖放/粘贴/命令行/转发、
文本对话框过滤器（*.treetop
在 *.pgx 后）、文件夹成员
都认；命令行至多 20 个、
坏文件明说退出 2、
kind="treetop" 标签
「Treetop」，usage 同步；
压缩包内成员不递归。过滤
器断言串同步更新 154 个既
有测试文件。

## 验证

新增 10 则守卫（演示文法、
完整形态含 module/include/
标签/断言/节点类/代码块/
谓词/POSIX 类、最小文法、
GBK、坏形态整份拒绝、文
件夹位置/坏文件跳过/去
重、压缩包内不递归、命令
行接受/坏文件/上限、文本
对话框展开与过滤器、大写
后缀）。目标测试、ruff
check/format、ADR 索引/
分层/动态执行门禁与全量
测试结果见提交信息。无界
面变化（过滤器后缀除
外），无截图。
