# ADR-1114: Pegen .gram 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Pegen 展开 + cli_args/bridge 承接面。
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
（ADR-1113）等，唯 CPython
的 pegen PEG 解析器生成器
文法 .gram 全路不认：拖放/
粘贴/命令行/转发、文本对话
框、文件夹成员都不收，
pegen 文法文件只能当未知
文件丢弃。pegen 的规则形
态（小写规则名 [返回类型]
[(memo)] : 分支序列、命
名条目、分隔收集、前瞻与
截断、{ 动作 }）和元指令
（@header/@subheader/
@trailer/@include）与既有
各族都不同，不能靠其他口
径冒充；.gram 是区分
pegen 文法的独立后缀。

## 决策

新增 Pegen 展开（与 Lemon
同口径）：严格解析 .gram
文法，抽成单个纯文本 .txt
进 typetype-import-pegen 缓
存，首行「Pegen 文法 文件
名」，逐件带类别标签渲染：

- 至少一条规则：小写规则名
  [返回类型] [(memo)] :
  分支序列，分支以 | 分隔、
  首分支可另起一行以 | 开
  头；条目含规则/大写记号
  引用、'字面量'、命名
  a=条目 与 a[类型]=条目、
  ( 分组 )、[ 可选 ]、量词
  ?/*/+、分隔收集
  ','.条目+、正/负前瞻
  &条目/!条目、急切
  &&条目、截断 ~，分支尾
  可选 { 动作 }；
- 元指令 @header/
  @subheader/@trailer 代码
  串（单引号/双引号/三引号
  均可）与 @include 相对
  .gram 路径：代码只标存
  在不渲染正文、不执行，
  @include 只渲染路径、不
  跟随读取被包含文件，动作
  按嵌套花括号/字符串/注
  释扫描配平；
- # 注释。

规则名、单例元指令、
@include 路径、同一分支
内命名变量不许重复，未知
元指令/形态、空分支、未闭
合整份拒绝。顶层四路+对话
框过滤器（*.gram 在
*.lemon 后）+文件夹全认，
命令行至多 20 个、坏文件明
说退出 2、kind="pegen" 标
签「Pegen」，包内不递归。

## 后果

- 正面：pegen 文法可直接当
  打字文本导入，与其他解析
  器生成器规格同一队列、同
  一缓存口径；返回类型/
  memo/命名条目/前瞻/截断
  等结构信息不丢。
- 代价：过滤器断言串同步更
  新既有测试文件；解析为严
  格子集，非文法形态整份拒
  绝而非部分抽取；规则标志
  只认 (memo)，未知标志整
  份拒绝（严格子集口径）。
- 无界面变化（过滤器后缀除
  外），无截图。
