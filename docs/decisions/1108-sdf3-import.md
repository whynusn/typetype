# ADR-1108: SDF3 .sdf3 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SDF3 展开 + cli_args/bridge 承接面。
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
（ADR-1107）等，唯 Spoofax
的 SDF3 语法定义 .sdf3 全
路不认：拖放/粘贴/命令行/
转发、文本对话框、文件夹
成员都不收，语法文件只能
当未知文件丢弃。

## 决策

新增 SDF3 展开（与 BNFC 同
口径）：严格解析 .sdf3，抽
成单个纯文本 .txt 进
typetype-import-sdf3 缓
存，首行「SDF3 语法 文件
名」，逐件带类别标签渲染：

- module 模块（须在首、至
  多一处，路径可带 /）；
- imports 导入（路径不许
  重复）；
- sorts 类别声明（不许重
  复）；
- context-free/lexical
  start-symbols 起始符号；
- context-free/lexical/
  syntax 产生式：Sort.Cons
  = 右部或 Sort = 右部，右
  部认模板 <<…>>（占位符
  <Sort> 抽引用）、类别引
  用、字符串字面量、字符类
  [...] 与 ~[...]、{Sort
  ","}* 列表符号、(…) 分
  组、| 交替、?/*/+ 后缀，
  可带 {left} 等属性（只渲
  染不执行）；
- lexical/context-free
  restrictions 跟随限制
  Sort -/- 符号；
- context-free priorities
  优先级链 Sort.Cons >
  Sort.Cons，可带 {left:
  …} 结合性组。

构造子 Sort.Cons 不许重
复；无 imports 时引用类
别/构造子须已定义（声明、
产生式左部或内置
LAYOUT/EOF），有 imports
时未定义引用可来自导入模
块、不硬拒。未知段落与未
闭合整份拒绝。顶层四路+
对话框过滤器（*.sdf3 在
*.cf 后）+文件夹全认，命
令行至多 20 个、坏文件明
说退出 2、kind="sdf3" 标
签「SDF3」，包内不递归。

## 后果

- 正面：SDF3 语法定义可
  直接当打字文本导入，与
  其他解析器生成器规格同
  一队列、同一缓存口径。
- 代价：过滤器断言串同步
  更新既有测试文件；解析
  为严格子集，段落外形态
  整份拒绝而非部分抽取。
- 无界面变化（过滤器后缀
  除外），无截图。
