# ADR-1059: ProVerif .pv 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> ProVerif 展开 + cli_args/bridge 承接面。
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
（ADR-1058），唯 ProVerif 安全协议模型
.pv 全路不认——模型文件只能改扩展名才
进来。格式事实：顶层声明以 '.' 结尾，
type/fun/const/reduc/equation/event/
table/channel/free/query/lemma/axiom/
restriction/set/let/process。有界构造
级对账，零新依赖，不调 ProVerif、不证
明。只认专用扩展名 .pv；未知顶层声明
头整份拒绝（include 形不读外部文件）。

## 决策

- **认的形**：.pv 后缀（大小写两形，
  判定一律 name.lower().endswith），顶
  层声明以括号深度 0 处的 '.' 切分
  （数字间小数点不算），末尾声明缺
  '.' 或 '.' 后有内容整份拒绝。顶层
  只认 type（可 [large]/[fixed]）/fun
  （名(类型,…):类型，可 [private]/
  [data]，无参形可省括号）/const 与
  free（名,…:类型，可 [private]）/
  reduc 与 equation（须含 =）/event
  （名可带类型表）/table（名(类型,
  …)）/channel（名,…）/query/lemma/
  axiom/restriction（正文非空）/set
  （选项 = 值）/let（名(参数) = 进程
  体非空）/process（正文非空）。至少
  一条 query/lemma/axiom/restriction
  或 process；process 至多一个；
  type/fun/const/event/table/channel/
  free/let 声明名同名不重。(* *) 嵌
  套块注释去掉，字符串原样保留且参
  与掩码切分；未闭合注释/字符串、括
  号不配平、未知顶层声明头整份拒绝；
  不读外部文件。
- **正文口径**：首行「ProVerif 模型
  文件名」（.pv 无理论名，用文件名
  stem），类型/函数/常量/归约/方程/
  事件/表/通道/自由名/查询/引理/公
  理/限制/设置/进程定义/主进程逐顶
  层声明一行并带中文类别标签，声明
  原文折叠空白后保留（含结尾 '.'）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-pv 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。
  行/字数封顶同 Tamarin（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示模型、方程/引理/公理/多
名声明、GBK 编码、坏形拒绝、文件夹位
置与去重、包内不递归、命令行接受/坏文
件/封顶、对话框过滤器与展开、桥接导入
地址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
