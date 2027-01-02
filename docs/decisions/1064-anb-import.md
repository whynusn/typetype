# ADR-1064: Alice & Bob .anb 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Alice & Bob 展开 + cli_args/bridge 承接面。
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
（ADR-1062）、Verifpal .vp（ADR-1063），
唯 OFMC/AnBx 的 Alice & Bob 协议记法
.anb 全路不认——协议文件只能改扩展名才
进来。格式事实：Protocol: 名开头，
Types: 段（Agent/Number/
Symmetric_key/Public_key/Private_key/
Function/Message 名表;），Knowledge:
段（主体: 知识项），Actions: 段
（A -> B: 消息，通道可带 *），可选
Goals: 段（X secret between A,B /
A authenticates B on X）。有界构造级
对账，零新依赖，不调 OFMC、不验证。只
认专用扩展名 .anb；未知段/类型/目标整
份拒绝（include 形不读外部文件）。

## 决策

- **认的形**：.anb 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  首行须为 Protocol: 名；段序固定
  Types: → Knowledge: → Actions: →
  Goals:（Goals 可选、出现则非空），
  段不重复、不乱序；类型只认七类；
  知识与动作主体须为已声明 Agent
  （入侵者 i 除外）；目标只认保密与
  （弱）认证两形且主体已声明。至少
  一个主体、一条知识与一条动作。#
  注释去掉；括号不同类配平、未知头
  整份拒绝；不读外部文件。
- **正文口径**：首行「Alice & Bob 协
  议 名」，类型/知识/动作/保密/认证
  逐单元一行并带中文类别标签，原文
  折叠空白后保留（含段头行）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-anb 缓存进同一文本预
  览队列。命令行至多 20 个、坏文件明
  说退出 2、usage 同步。压缩包内成员
  不递归（同既有形式化格式口径）。行/
  字数封顶同 Verifpal（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示协议、星号通道无目标、
GBK 编码、坏形拒绝、文件夹位置与去重、
包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大
写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行
与全量分片结果见提交信息。本阶段无可
见界面变化（过滤器后缀除外），无截图。
