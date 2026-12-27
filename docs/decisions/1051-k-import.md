# ADR-1051: K 规约 .k 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> K 展开 + cli_args/bridge 承接面。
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
（ADR-1049）、Maude .maude（ADR-1050），
唯 K Framework 重写规约文件 .k 全路不
认——规约文件只能改扩展名才进来，且按纯
文本收会把注释原样塞给跟打。格式事实：
.k 顶层是 requires "file.k" 文件依赖与
module NAME ... endmodule 模块（模块名
可含连字符/数字，如 SIMPLE-UNTYPED），
模块内声明有 imports/syntax（另有
syntax priority/left/right/non-assoc
形）/configuration/rule/context/
alias/claim，以行首关键字切分、深缩进续
行折一行，// 行注释与 /* */ 块注释，字
符串字面量是原文载体。有界构造级对账，
零新依赖，不调 K 工具、不验证。只认专用
扩展名 .k；参数化 module NAME{Sort}
明确不认（整份拒绝），未知声明关键字同
样整份拒绝。

## 决策

- **认的形**：.k 后缀（大小写两形，判定一
  律 name.lower().endswith）。未知顶层
  内容、未知声明关键字、声明形不符、模
  块未闭合、没有定义、模块重名整份拒
  绝，不按后缀猜。顶层只许 requires
  "file.k"（只许在模块之前、同文件不重
  复）与 module 头一行、endmodule 行
  收尾；模块内声明按行首关键字切分，深
  缩进续行与 |/requires/ensures 起头的
  续行折成一行、文字不丢，其余行（未知
  声明关键字等）整份拒绝。imports 须恰
  一个模块名（可带 public/private），
  syntax 须 Sort ::= 产生式（顶层 | 分
  段每段非空）或 priority（须 > 两侧非
  空）/left/right/non-assoc 形，
  configuration 须尖括号标签
  <tag>...</tag> 配对（尖括号不计入括
  号配平，标签单独栈式校验），rule/
  alias/claim 须 => 两侧非空，context
  须 HOLE（或 => 形）；只有
  imports/requires、没有定义的规约整份
  拒绝。括号 ()/[]/{} 配平，字符串内不
  认注释。
- **正文口径**：首行「K 规约」，文件依赖/
  模块头与各声明逐条折成一行并带中文类
  别标签（文件依赖/模块/导入/语法/配置/
  规则/上下文/规则别名/断言）；注释去
  掉，字符串字面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  k 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形式化格
  式口径）。行/字数封顶同 Maude 规约
  （100000 行 / 16000000 字），文件封顶
  64MiB，编码走 decode_local_text（GBK
  照收）。

## 验证

新增守卫（演示规约多模块、requires 与
public 导入/块注释/字符串、深缩进续行折
行、GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff check/
format、ADR 索引/分层/动态执行与全量分
片结果见提交信息。本阶段无可见界面变化
（过滤器后缀除外），无截图。
