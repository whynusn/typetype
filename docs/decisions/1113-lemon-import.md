# ADR-1113: Lemon .lemon 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Lemon 展开 + cli_args/bridge 承接面。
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
（ADR-1112）等，唯 SQLite 的
Lemon LALR 解析器生成器文法
.lemon 全路不认：拖放/粘贴/
命令行/转发、文本对话框、文
件夹成员都不收，Lemon 文法
文件只能当未知文件丢弃。
Lemon 的规则形态（小写非终
结符 ::= 符号序列 .、句点后
[记号] 优先级覆盖与 { C 动
作 }）和指令集（%fallback/
%wildcard/%token_class 等）
与既有各族都不同，不能靠其
他口径冒充；.y 已被 Bison
口径占用，.lemon 是区分
Lemon 文法的独立后缀。

## 决策

新增 Lemon 展开（与 Lezer
同口径）：严格解析 .lemon
文法，抽成单个纯文本 .txt
进 typetype-import-lemon 缓
存，首行「Lemon 文法 文件
名」，逐件带类别标签渲染：

- 至少一条规则：小写非终结
  符 [(标签)] ::= 符号序列 .，
  符号大写为记号、小写为非
  终结符或记号类，各可带
  (标签)，右部可空（空产生
  式），句点后可带 [记号] 优
  先级覆盖与 { C 动作 }；
- 单参指令 %name/
  %token_prefix/%start_symbol/
  %stack_size；结合性
  %left/%right/%nonassoc（记
  号列表句点结尾）；%fallback
  记号回退、%wildcard 通配记
  号、%token_class 记号类
  （成员以 | 分隔）；
- %type/%destructor 非终结符
  类型与析构；%token_type/
  %default_type/%extra_argument/
  %extra_context 类型块（渲染
  折叠后的类型文本）；
- %include/%code 与
  %parse_accept/%parse_failure/
  %syntax_error/%stack_overflow/
  %token_destructor/
  %default_destructor 处理代
  码块：C 代码只标存在不渲染
  正文、不执行，代码块按嵌套
  花括号/字符串/字符/注释扫
  描配平；
- %ifdef/%ifndef/%else/%endif
  条件编译，嵌套须配平、%else
  每层至多一条。

单例指令、结合性记号、回退
源、记号类名与成员、%type/
%destructor 对象、规则内标
签不许重复，记号类名不许与
规则左部同名，未知指令/形
态、未闭合整份拒绝。顶层四
路+对话框过滤器（*.lemon 在
*.grammar 后）+文件夹全认，
命令行至多 20 个、坏文件明
说退出 2、kind="lemon" 标签
「Lemon」，包内不递归。

## 后果

- 正面：Lemon 文法可直接当
  打字文本导入，与其他解析
  器生成器规格同一队列、同
  一缓存口径；结合性/回退/
  记号类/条件编译等结构信息
  不丢。
- 代价：过滤器断言串同步更
  新既有测试文件；解析为严
  格子集，非文法形态整份拒
  绝而非部分抽取；条件编译
  两分支重复声明同一单例指
  令会被拒（严格子集口径）。
- 无界面变化（过滤器后缀除
  外），无截图。
