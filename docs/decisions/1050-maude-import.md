# ADR-1050: Maude 规约 .maude 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Maude 展开 + cli_args/bridge 承接面。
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
（ADR-1049），唯 Maude 重写逻辑规约文件
.maude 全路不认——规约文件只能改扩展名才
进来，且按纯文本收会把注释原样塞给跟打。
格式事实：.maude 是 fmod/mod/omod/th/
fth/oth 顶层块序列，块以 endfm/endm/
endom/endth/endfth/endoth 收尾，块头可
带 {参数表}，块内声明有 protecting/
extending/including/sort(s)/
subsort(s)/op(s)/var(s)/eq/ceq/rl/
crl/mb/cmb/class/subclass/msg(s)，
每条声明以空格加句点收尾，*** 行注释与
***( ) 块注释（括号配平），字符串字面
量是原文载体。有界构造级对账，零新依赖，
不调 Maude、不验证。只认专用扩展名
.maude；load/in/set/red 等顶层命令不认
（未知顶层整份拒绝）。

## 决策

- **认的形**：.maude 后缀（大小写两形，判
  定一律 name.lower().endswith）。未知顶
  层内容、未知块内声明关键字、声明形不
  符、块未闭合或 end 错配、没有定义、模
  块重名整份拒绝，不按后缀猜。顶层只许
  fmod/mod/omod/th/fth/oth 块（头一
  行、配对的 end 行收尾）；块内声明按括
  号外「空格+句点」收尾逐条切分（同行多
  条也切开），深缩进续行折成一行、文字不
  丢，声明缺句点收尾整份拒绝。导入须有
  模块名（可带实例化/求和/重命名尾巴），
  sort 恰一个名、sorts 至少一个且同块
  不重名，subsort/subclass 须有 < 两
  侧名，op/msg 须有名、冒号与 -> 后结
  果类，var 恰一个名、vars 至少一个且
  同块不重名并须有冒号后类，eq 须有等
  号、ceq 另须 if，rl 须有 =>、crl 另
  须 if，mb 须有冒号、cmb 另须 if，
  class 须有名（可带 | 属性表）；只有
  导入/变量、没有定义的模块整份拒绝。
- **正文口径**：块头与各声明逐条折成一行并
  带中文类别标签（功能模块/模块/对象模
  块/理论/功能理论/对象理论/保护导入/
  扩展导入/包含导入/类/子类/运算/变量/
  方程/条件方程/规则/条件规则/成员/条
  件成员/对象类/对象子类/消息）；注释去
  掉，字符串字面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  maude 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形式化格
  式口径）。行/字数封顶同 Why3 程序
  （100000 行 / 16000000 字），文件封顶
  64MiB，编码走 decode_local_text（GBK
  照收）。

## 验证

新增守卫（演示规约、参数化模块/对象模块/
块注释、深缩进续行折行、GBK 编码、坏形拒
绝、文件夹位置与去重、包内不递归、命令行
接受/坏文件/封顶、对话框过滤器与展开、桥
接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态执
行与全量分片结果见提交信息。本阶段无可见
界面变化（过滤器后缀除外），无截图。
