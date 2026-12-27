# ADR-1060: EasyCrypt .ec 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> EasyCrypt 展开 + cli_args/bridge 承接面。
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
（ADR-1057）、Tamarin .spthy
（ADR-1058）、ProVerif .pv（ADR-1059），
唯 EasyCrypt 密码证明理论 .ec 全路不
认——理论文件只能改扩展名才进来。格式
事实：顶层命令以 '.' 结尾，require/
import/export/type/op/pred/module/
lemma/theorem/axiom/section/end/
declare/instance/class/theory/abbrev/
notation/hint/search/print/exit/clone，
local/global/abstract 作修饰，
proof...qed 作证明段。有界构造级对
账，零新依赖，不调 EasyCrypt、不证
明。只认专用扩展名 .ec；未知顶层命令
头整份拒绝（include 形不读外部文件）。

## 决策

- **认的形**：.ec 后缀（大小写两形，
  判定一律 name.lower().endswith），顶
  层命令以括号深度 0 处、其后为空白
  或文末的 '.' 切分（限定名里的 '.'
  与数字间小数点不算），末尾命令缺
  '.' 或 '.' 后有内容整份拒绝。顶层
  只认 require（import/export 可选）/
  import/export/type（可带类型参数与
  = 定义）/op 与 pred（可 [abstract]
  等属性，名后须带参数与 : 类型或 =
  定义体）/module（可 module type，
  名后带参数、: 签名或 = 模块体）/
  lemma/theorem/axiom（名后须 : 陈
  述）/section/theory/class/end/
  declare/instance/abbrev/notation/
  hint/search/print/exit/clone；
  local/global/abstract 修饰剥掉后按
  内层命令判定；proof...qed 之间逐句
  作证明脚本，qed 无 proof、proof 未
  收尾整份拒绝。至少一条 lemma/
  theorem/axiom 或 module/op 定义；
  type/op/pred/module/lemma/theorem/
  axiom 声明名同名不重。(* *) 嵌套
  块注释去掉，字符串原样保留且参与
  掩码切分；未闭合注释/字符串、括号
  不配平、未知顶层命令头整份拒绝；
  不读外部文件。
- **正文口径**：首行「EasyCrypt 理论
  文件名」（.ec 无理论名，用文件名
  stem），引入/导入/导出/类型/算子/
  谓词/模块/引理/定理/公理/节/结束/
  声明/实例/类/理论/缩写/记号/提示/
  搜索/打印/退出/克隆/证明/证毕逐顶
  层命令一行并带中文类别标签，命令
  原文折叠空白后保留（含结尾 '.'）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-ec 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。
  行/字数封顶同 ProVerif（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示理论、理论/定理/修饰词、
GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导入地址
与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
