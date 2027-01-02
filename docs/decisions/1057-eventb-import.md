# ADR-1057: Event-B .bum/.buc 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Event-B 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 两个后缀。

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
（ADR-1056），唯 Event-B 的 Rodin 形
.bum（机器）/.buc（上下文）全路不认——模
型文件只能改扩展名才进来，且按纯文本收会
把 XML 标签原样塞给跟打。格式事实：.bum
根 org.eventb.core.machineFile、.buc 根
org.eventb.core.contextFile，子元素同前
缀，文字在 identifier/label/predicate/
assignment/target 属性里；机器含变量/不
变式/变体/事件（参数/卫式/动作/见证），
上下文含载体集/常量/公理。有界构造级对
账，零新依赖，不调 Rodin、不生成证明义
务。只认专用扩展名 .bum/.buc；未知元素
整份拒绝。

## 决策

- **认的形**：.bum/.buc 后缀（大小写两
  形，判定一律 name.lower().endswith），
  根须与后缀对账（机器/上下文不可串）。
  机器子元素只认 seesContext/
  refinesMachine/variable/invariant/
  variant/event，事件内只认 parameter/
  guard/action/witness/refinesEvent；
  上下文只认 extendsContext/
  carrierSet/constant/axiom。
  identifier/label 须齐全且同作用域不
  重，predicate/assignment/target/
  expression 须非空，theorem/convergence
  取值须合法；机器至少一事件，上下文至
  少一载体集/常量/公理/扩展。未知元
  素、空标识、ENTITY 声明整份拒绝；
  看见/精化/扩展只渲染目标名，不读外部
  文件。
- **正文口径**：首行「Event-B 机器」或
  「Event-B 上下文」，看见/精化/扩展/
  变量/不变式/变体/事件/参数/卫式/动
  作/见证/载体集/常量/公理逐条一行并
  带中文类别标签，定理公理/不变式标
  「定理」，注释随行。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-eventb 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Petri 网
  （100000 行 / 16000000 字），文件
  封顶 64MiB，XML 走有界单点（GBK 编
  码声明回落照收）。

## 验证

新增守卫（演示机器、上下文/精化/定理、
GBK 编码、坏形拒绝、文件夹位置与去重、
包内不递归、命令行接受/坏文件/封顶、对
话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
