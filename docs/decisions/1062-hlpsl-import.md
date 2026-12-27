# ADR-1062: AVISPA .hlpsl 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> HLPSL 展开 + cli_args/bridge 承接面。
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
.spdl（ADR-1061），唯 AVISPA 高层协议
规格 .hlpsl 全路不认——协议文件只能改
扩展名才进来。格式事实：role 名(参数)
[played_by 名] def= local/init/
transition/composition/const/
intruder_knowledge 段 end role，末尾可
带 goal secrecy_of/authentication_on
… end goal。有界构造级对账，零新依赖，
不调 AVISPA、不验证。只认专用扩展名
.hlpsl；未知顶层/段头整份拒绝（include
形不读外部文件）。

## 决策

- **认的形**：.hlpsl 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层只认 role 块与至多一个 goal 块；
  role 头须 role 名后可带参数表、可带
  played_by 名、须 def=，体内只认
  local/const（含 ':'）/init（含
  ':='）/transition（每条编号转移含
  '=|>'）/composition（含 '('）/
  intruder_knowledge（含 '='）段，
  同段不重复、段前残字整份拒绝；goal
  体只认 secrecy_of/authentication_on
  目标项。至少一条 role 且至少一条转
  移/组合；role 名不重，空 role 整份
  拒绝。% 注释去掉；括号不同类配平、
  未知头整份拒绝；不读外部文件。
- **正文口径**：首行「AVISPA 协议 文件
  名」（.hlpsl 无协议名保证，用文件名
  stem），角色/本地/初始/转移/组合/常
  量/攻击者知识/目标/保密/认证逐单元
  一行并带中文类别标签，原文折叠空白
  后保留（含 end role/end goal 行）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-hlpsl 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。
  行/字数封顶同 Scyther（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示协议、无 goal 与无
played_by、GBK 编码、坏形拒绝、文件夹
位置与去重、包内不递归、命令行接受/坏
文件/封顶、对话框过滤器与展开、桥接导
入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除外），无截
图。
