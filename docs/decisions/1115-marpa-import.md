# ADR-1115: Marpa .slif 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Marpa 展开 + cli_args/bridge 承接面。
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
（ADR-1114）等，唯 Marpa 的
Scanless DSL 文法 .slif 全路
不认：拖放/粘贴/命令行/转
发、文本对话框、文件夹成员
都不收，Marpa 文法文件只能
当未知文件丢弃。Marpa 的
双层文法形态（G1 规则
::= 与 L0 词素规则 ~、量词
规则、副词、:start/:default/
:discard/:lexeme 声明、事件
与不可达符号默认）和既有各
族都不同，不能靠其他口径冒
充；.slif 是区分 Marpa 文法
的独立后缀。

## 决策

新增 Marpa 展开（与 Pegen 同
口径）：严格解析 .slif 文法，
抽成单个纯文本 .txt 进
typetype-import-marpa 缓存，
首行「Marpa 文法 文件名」，
逐件带类别标签渲染：

- G1 规则：符号/尖括号符号
  ::= 分支序列，分支以 |
  分隔、|| 分隔低优先级分
  支，分支是符号/尖括号符
  号/'字面量' 序列加可选副
  词 action（名字/::名字/
  [名字, ...]）/bless/rank/
  assoc/name/null-ranking；
  量词规则为单个条目紧贴
  + 或 *，可带 separator/
  proper 副词，不许再有分支；
- L0 词素规则：符号 ~ 模式
  序列，模式含符号/'字面
  量'/字符类 [...]（含转义
  与 [:posix:] 类）与紧贴量
  词 ?/*/+，分支以 | 分隔；
- 声明：:start ::= 符号、
  :default ::= action/bless
  副词、lexeme default =
  action/latm/forgiving 副
  词、discard default =
  event 副词、:discard ~ 模
  式（可带 event 副词）、
  :lexeme ~ 符号（可带
  pause/event/priority/
  latm/forgiving 副词）、
  event 名字 = completed/
  predicted/nulled 符号、
  inaccessible is ok/warn/
  fatal by default；
- # 注释。

至少一条 G1 规则；单例声
明、事件名、:lexeme 符号、
同一分支内副词不许重复，
G1 与 L0 同名左部不许并存，
未知声明/副词/形态、空分
支、未闭合整份拒绝。只渲染
不验证引用目标存在、不执行
动作。顶层四路+对话框过滤
器（*.slif 在 *.gram 后）+
文件夹全认，命令行至多 20
个、坏文件明说退出 2、
kind="marpa" 标签「Marpa」，
包内不递归。

## 后果

- 正面：Marpa 文法可直接当
  打字文本导入，与其他解析
  器生成器规格同一队列、同
  一缓存口径；G1/L0 双层、
  量词规则、副词与事件声明
  等结构信息不丢。
- 代价：过滤器断言串同步更
  新既有测试文件；解析为严
  格子集，非文法形态整份拒
  绝而非部分抽取；L0 模式
  只认符号/字面量/字符类序
  列，未知形态整份拒绝（严
  格子集口径）。
- 无界面变化（过滤器后缀除
  外），无截图。
