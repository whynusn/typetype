# ADR-1058: Tamarin .spthy 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Tamarin 展开 + cli_args/bridge 承接面。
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
K .k（ADR-1051）、B 机器 .mch
（ADR-1052）、VDM-SL .vdmsl
（ADR-1053）、Lustre .lus（ADR-1054）、
UPPAAL .xta（ADR-1055）、Petri 网 .pnml
（ADR-1056）、Event-B .bum/.buc
（ADR-1057），唯 Tamarin 安全协议理论
.spthy 全路不认——理论文件只能改扩展名才
进来。格式事实：theory 名 begin … end，
内含 builtins/functions/equations 声明、
rule 规则（[前提] --[动作]-> [结论]）、
lemma/restriction（公式在双引号里）、
predicates 谓词。有界构造级对账，零新依
赖，不调 Tamarin、不证明。只认专用扩展
名 .spthy；未知顶层单元整份拒绝。

## 决策

- **认的形**：.spthy 后缀（大小写两形，
  判定一律 name.lower().endswith），理
  论头 theory 名 begin 与尾 end 须对
  账，end 后不得有内容。顶层只认
  builtins（已知内置名）/functions
  （名/元数，可 [private]）/equations
  （逐条 lhs = rhs）/rule（可带
  (modulo …) 与 let … in，前提/动作/
  结论事实表，结论非空）/lemma 与
  restriction（可带属性，引理可带
  all-traces/exists-trace，公式须是非
  空双引号串）/predicates（须含
  <=>）/options。至少一规则；规则/引
  理/限制同名不重。/* */ 嵌套块注释
  去掉，字符串原样保留且参与掩码切分；
  未闭合注释/字符串、括号不配平、未知
  顶层单元整份拒绝；不读外部文件。
- **正文口径**：首行「Tamarin 理论
  名」，内置/函数/方程/规则/引理/限制/
  谓词/选项逐顶层单元一行并带中文类别
  标签，单元原文折叠空白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-spthy 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Event-B
  （100000 行 / 16000000 字），文件
  封顶 64MiB，编码走 decode_local_text
  单点（GBK 照收）。

## 验证

新增守卫（演示理论、私有函数/let/属性/
谓词、GBK 编码、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导入地址与
大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
