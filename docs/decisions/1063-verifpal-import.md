# ADR-1063: Verifpal .vp 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Verifpal 展开 + cli_args/bridge 承接面。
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
（ADR-1058）、ProVerif .pv（ADR-1059）、
EasyCrypt .ec（ADR-1060）、Scyther
.spdl（ADR-1061）、AVISPA .hlpsl
（ADR-1062），唯 Verifpal 协议模型 .vp
全路不认——协议文件只能改扩展名才进
来。格式事实：attacker[active|passive]
开头，principal 名[ knows/generates/
leaks/赋值/表达式 ] 块，主体间
A -> B: 消息 行，phase[n] 阶段行，末
尾 queries[ confidentiality?/
authentication?/freshness?/
unlinkability?/equivalence? … ]。有界
构造级对账，零新依赖，不调 Verifpal、
不验证。只认专用扩展名 .vp（与 Viper
.vpr、ProVerif .pv 互不重叠）；未知顶
层/主体语句/查询整份拒绝（include 形
不读外部文件）。

## 决策

- **认的形**：.vp 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层只认至多一个且须在最前的
  attacker[active|passive]、principal
  块、消息行、phase[n] 行与至多一个
  queries 块（queries 后不再认主体/
  消息）；主体体内只认 knows
  public/private/password、generates、
  leaks、赋值与裸表达式，同主体可多
  块、空主体整份拒绝；查询只认五类
  查询项。至少一个主体，且至少一条
  消息或一个 queries 块；消息端点须
  为已声明主体。// 注释去掉；括号不
  同类配平、未知头整份拒绝；不读外
  部文件。
- **正文口径**：首行「Verifpal 协议 文
  件名」（.vp 无协议名保证，用文件名
  stem），攻击者/主体/知道/生成/泄漏/
  赋值/表达式/消息/阶段/查询/保密/认
  证/新鲜/不可链接/等价逐单元一行并
  带中文类别标签，原文折叠空白后保
  留（含结束 ] 行）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-vp 缓存进同一文本预
  览队列。命令行至多 20 个、坏文件明
  说退出 2、usage 同步。压缩包内成员
  不递归（同既有形式化格式口径）。行/
  字数封顶同 AVISPA（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示协议、被动攻击者无查
询、GBK 编码、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地
址与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行
与全量分片结果见提交信息。本阶段无可
见界面变化（过滤器后缀除外），无截图。
