# ADR-1112: Lezer .grammar 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Lezer 展开 + cli_args/bridge 承接面。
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
（ADR-1111）等，唯
CodeMirror 的 Lezer 解析器
生成器文法 .grammar 全路不
认：拖放/粘贴/命令行/转
发、文本对话框、文件夹成
员都不收，编辑器文法文件
只能当未知文件丢弃。Lezer
是 LR/GLR 增量解析体系，
文法形态（@top/@tokens/
@skip/@precedence）与既有
各族都不同，不能靠其他口
径冒充。

## 决策

新增 Lezer 展开（与 JJTree
同口径）：严格解析
.grammar 文法，抽成单个纯
文本 .txt 进
typetype-import-lezer 缓
存，首行「Lezer 文法 文件
名」，逐件带类别标签渲染：

- 至少一条 @top 顶层规则
  （可多条）；普通/模板规则
  名后可带 <参数> 与 [属性]，
  属性含 @name/@isGroup/
  @dialect/@dynamicPrecedence/
  @export 等伪属性与普通
  prop（值可为标识符/字符
  串/数字/{参数} 拼接）；
- 至多一份 @precedence（名
  后可带 @left/@right/@cut）；
- @skip 跳过表达式，可带作
  用域规则块；空跳过必须带
  块；
- @tokens 词法块：词法规
  则、字面声明（可带属
  性）、@precedence 词法优
  先级；@local tokens 局部
  词法块含至多一条 @else
  兜底；
- @external tokens（可带
  @conflict）/specialize/
  extend/prop 外部声明、
  @context、至多一份
  @dialects、@detectDelim；
  外部模块只标路径不加载；
- 表达式含序列、| 选择、后
  缀 ?/*/+、分组、字符串字
  面、字符集 $[...]/![...]、
  内置集 @digit/@asciiLetter/
  @asciiLowercase/
  @asciiUppercase/@whitespace/
  @eof、_ 任意字符、!优先级
  标记、~歧义标记、
  @specialize/@extend 特化、
  模板调用与内联规则。

规则/词法/外部词法名不许
重复（局部词法块内独立登
记），字符范围倒置、空选
择支、双后缀、标记带后
缀、未知指令/伪属性/内置
集、未闭合整份拒绝。顶层
四路+对话框过滤器
（*.grammar 在 *.jjt 后）+
文件夹全认，命令行至多 20
个、坏文件明说退出 2、
kind="lezer" 标签「Lezer」，
包内不递归。

## 后果

- 正面：Lezer 文法可直接当
  打字文本导入，与其他解析
  器生成器规格同一队列、同
  一缓存口径；优先级/跳过/
  局部词法等结构信息不丢。
- 代价：过滤器断言串同步更
  新既有测试文件；解析为严
  格子集，非文法形态整份拒
  绝而非部分抽取。
- 无界面变化（过滤器后缀除
  外），无截图。
