# ADR-1049: Why3 程序 .mlw 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Why3 展开 + cli_args/bridge 承接面。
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
Viper .vpr（ADR-1048），唯 Why3 演绎验
证平台的程序文件 .mlw 全路不认——程序文
件只能改扩展名才进来，且按纯文本收会把注
释原样塞给跟打。格式事实：.mlw 是
theory/module 顶层块序列，块以 end 收
尾，块内声明有 use/clone/import/
export/type/inductive/constant/
function/predicate/axiom/lemma/goal/
val/let/exception/scope/namespace/
meta，(* *) 嵌套注释（(*) 是乘法运算符
名），字符串字面量是原文载体。有界构造级
对账，零新依赖，不调 Why3、不验证。只认
专用扩展名 .mlw。

## 决策

- **认的形**：.mlw 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  内容、声明形不符、括号/end 不闭合、没
  有定义、重名整份拒绝，不按后缀猜。顶层
  只许 theory/module 块（头一行、配平的
  end 行收尾，begin/match/try/scope 等
  内层 end 计入配平）；块内声明按行首关键
  字切分（缩进至多两格、不在括号内、上一
  行非续行），缩进更深的整块折成一行渲
  染、文字不丢。function/predicate 须有
  类型或定义体，constant/val 须有类型，
  axiom/lemma/goal 须有名与冒号后正文，
  inductive 须有等号，let 须有等号，
  exception 名须大写开头，use/clone/
  import/export 须有目标名，meta 须有字
  符串；同块同命名空间重名、块重名拒绝。
- **正文口径**：块头与各声明逐条折成一行并
  带中文类别标签（理论/模块/使用/克隆/导
  入/导出/类型/归纳类型/常量/函数/谓词/
  公理/引理/目标/声明/定义/异常/作用域/
  命名空间/元信息）；注释去掉，字符串字
  面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  mlw 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Viper 程序
  （100000 行 / 16000000 字），文件封顶
  64MiB，编码走 decode_local_text（GBK
  照收）。

## 验证

新增守卫（演示程序、克隆/归纳类型/嵌套注
释、深缩进整块折行、GBK 编码、坏形拒绝、
文件夹位置与去重、包内不递归、命令行接受/
坏文件/封顶、对话框过滤器与展开、桥接导
入地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
