# ADR-1119: JSGF .jsgf 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> JSGF 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音文法族已认 GRXML
.grxml（ADR-1011），解析
器生成器族已认 ANTLR
.g4（ADR-1079）、JavaCC
.jj（ADR-1093）、Bison
.y/.ypp（ADR-1096）、
Flex .l/.lex
（ADR-1097）、Menhir
.mly（ADR-1101）、
ocamllex .mll
（ADR-1102）、Jison
.jison（ADR-1103）、
Coco/R .atg
（ADR-1104）、SableCC
.sablecc（ADR-1105）、
LALRPOP .lalrpop
（ADR-1106）、BNFC .cf
（ADR-1107）、SDF3
.sdf3（ADR-1108）、
Rascal .rsc
（ADR-1109）、Alex .x
（ADR-1110）、JJTree
.jjt（ADR-1111）、Lezer
.grammar（ADR-1112）、
Lemon .lemon
（ADR-1113）、Pegen
.gram（ADR-1114）、
Marpa .slif
（ADR-1115）、Pegex .pgx
（ADR-1116）、Treetop
.treetop（ADR-1117）、
Citrus .citrus
（ADR-1118）等，唯 Java
Speech API 的 JSGF 语音
识别文法 .jsgf 全路不
认：拖放/粘贴/命令行/转
发、文本对话框、文件夹
成员都不收，JSGF 文法文
件只能当未知文件丢弃。
JSGF 的形态（#JSGF 头
行、grammar 限定名、
import 通配、public 入
口规则、权重 /数值/、标
签 { ... }、可选组
[...]、特殊引用 <NULL>/
<VOID>）和既有各族都不
同，不能靠其他口径冒
充；.jsgf 是区分 JSGF
文法的独立后缀。

## 决策

新增 JSGF 展开（与 Citrus
同口径）：严格解析
.jsgf 文法，抽成单个纯
文本 .txt 进
typetype-import-jsgf
缓存，首行「JSGF 文法
文件名」，逐件带类别标签
渲染：

- 文件以头行 #JSGF V1.0
  开头（可带字符集与区
  域，如 UTF-8 en-US，头
  前只许注释），其后恰好
  一个 grammar 限定名声
  明；再是 import 导入
  （限定名或 .* 通配，不
  许重复）；最后是规则，
  其后不许再有其他内容；
- 规则至少一条且至少一
  条 public 公开规则作入
  口，规则名
  [A-Za-z_][A-Za-z0-9_-]*
  不许重复，保留字
  （grammar/import/
  public/NULL/VOID）不
  许作规则名或裸词元；
- 表达式：选择（| 分隔
  分支，分支不许为空）与
  并置序列；条目可带权重
  /数值/（非负小数，至
  多一个）、后缀量词
  * +（至多一个，可选组
  不许带）与标签
  { ... }（非空、不许嵌
  套花括号）；
- 原子：词元（裸词可含
  连字符/撇号/点但须以
  字母数字收尾，或双引号
  引用串非空含转义）、规
  则引用 <名字>（可带限
  定名前缀，特殊引用
  <NULL>/<VOID> 放
  行）、括号组与可选组
  [...]；// 与 /* */
  注释。

只渲染不验证引用目标存
在、不做识别；未知形
态、空表达式/分支/组、
未闭合整份拒绝；不调外
部工具。编码走
decode_local_text 单点；
文件封顶 64MiB，行/字数
封顶同 Citrus。

承接面与 Citrus 同口径：顶
层拖放/粘贴/命令行/转发、
文本对话框过滤器（*.jsgf
在 *.citrus 后）、文件夹
成员都认；命令行至多 20
个、坏文件明说退出 2、
kind="jsgf" 标签
「JSGF」，usage 同步；
压缩包内成员不递归。过滤
器断言串同步更新 156 个既
有测试文件。

## 验证

新增 10 则守卫（命令文法
示例、完整形态含字符集/
区域/import 通配与具名/
权重/标签/可选组/量词/
引用串/特殊引用/限定引
用/连字符规则名、最小文
法、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳
过/去重、压缩包内不递
归、命令行接受/坏文件/
上限、文本对话框展开与
过滤器、大写后缀）。目
标测试、ruff
check/format、ADR 索引/
分层/动态执行门禁与全量
测试结果见提交信息。无界
面变化（过滤器后缀除
外），无截图。
