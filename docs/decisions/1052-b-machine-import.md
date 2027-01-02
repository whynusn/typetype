# ADR-1052: B 机器 .mch 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> B 机器展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

形式化族已认 SMT-LIB .smt2（ADR-1029）、
TPTP .tptp（ADR-1030）、TLA+ .tla
（ADR-1031）、Alloy .als（ADR-1032）、
Promela .pml（ADR-1033）、NuSMV .smv
（ADR-1034）、PRISM .prism（ADR-1035）、
mCRL2 .mcrl2（ADR-1036）、CSP .csp
（ADR-1037）、Lean .lean（ADR-1038）、Coq
.v（ADR-1039）、Isabelle .thy
（ADR-1040）、Agda .agda（ADR-1041）、
Idris .idr（ADR-1042）、Dafny .dfy
（ADR-1043）、F* .fst（ADR-1044）、ATS
.dats（ADR-1045）、PVS .pvs
（ADR-1046）、Boogie .bpl（ADR-1047）、
Viper .vpr（ADR-1048）、Why3 .mlw
（ADR-1049）、Maude .maude（ADR-1050）、
K .k（ADR-1051），唯 B 方法机器文件
.mch 全路不认——机器文件只能改扩展名才
进来，且按纯文本收会把注释原样塞给跟
打。格式事实：.mch 是 MACHINE Name
（可带参数）头、按规范顺序排列的子句
（CONSTRAINTS/SEES/INCLUDES/
PROMOTES/EXTENDS/USES/SETS/抽象与具
体常量/PROPERTIES/抽象与具体变量/
INVARIANT/ASSERTIONS/DEFINITIONS/
INITIALISATION/OPERATIONS）、END 收
尾；/* */ 块注释可嵌套，字符串字面量是
原文载体。有界构造级对账，零新依赖，不
调 B 工具、不验证。只认专用扩展名
.mch；REFINEMENT/IMPLEMENTATION
不是 .mch，明确不认，未知子句同样整份
拒绝。

## 决策

- **认的形**：.mch 后缀（大小写两形，判定
  一律 name.lower().endswith）。机器头
  须 MACHINE 标识符（可带参数表），末
  行须 END；子句与机器头同缩进、行首关
  键字切分，子句体可同行起头、续行折一
  行。子句不重复、不乱序（DEFINITIONS
  位置不定，不进顺序校验），子句体非
  空；引用子句（SEES/INCLUDES/
  PROMOTES/EXTENDS/USES）须机器名
  （可带参数）逗号表，常量/变量子句须
  标识符逗号表且不重名，SETS 分段非
  空，DEFINITIONS 每段须 ==，
  OPERATIONS 逐操作切分（可选出参
  <--、操作名可带入参、= 起头，操作不
  重名、操作体非空）。只有引用/初始化
  子句、没有定义的机器整份拒绝。括号
  ()/[]/{} 配平，字符串内不认注释，块
  注释可嵌套。
- **正文口径**：首行「B 机器」，机器头与各
  子句逐条折成一行并带中文类别标签（机
  器/约束/可见/包含/提升/扩展/使用/集
  合/常量/性质/变量/不变式/断言/定义/
  初始化，OPERATIONS 逐操作带「操作」
  标签）；注释去掉，字符串字面量原样保
  留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都
  认；抽成单个纯文本 .txt 进 typetype-
  import-bmachine 缓存进同一文本预览队
  列。命令行至多 20 个、坏文件明说退出
  2、usage 同步。压缩包内成员不递归
  （同既有形式化格式口径）。行/字数封顶
  同 K 规约（100000 行 / 16000000
  字），文件封顶 64MiB，编码走
  decode_local_text（GBK 照收）。

## 验证

新增守卫（演示机器参数与全子句、包含/
定义/嵌套块注释/字符串、同行子句体、GBK
编码、坏形拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封顶、对话框过
滤器与展开、桥接导入地址与大写后缀）。目
标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交
信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
