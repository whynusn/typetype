# ADR-1061: Scyther .spdl 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Scyther 展开 + cli_args/bridge 承接面。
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
EasyCrypt .ec（ADR-1060），唯 Scyther
密码协议描述 .spdl 全路不认——协议文件
只能改扩展名才进来。格式事实：protocol
名(参数) { role 名 { fresh/var/
send_N/recv_N/claim 语句; } } 加
usertype/hashfunction/secret/const/
intruderknowledge/inverseKeys 顶层声
明（';' 结尾）。有界构造级对账，零新依
赖，不调 Scyther、不验证。只认专用扩展
名 .spdl；未知顶层/角色语句头整份拒绝
（include 形不读外部文件）。

## 决策

- **认的形**：.spdl 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层只认 protocol（名后可带参数表，
  体内只认 role 块）与 usertype/
  hashfunction/const（标识符表）/
  secret（名后可带参数表）/
  intruderknowledge（正文非空）/
  inverseKeys（一对标识符）声明；
  role 体内只认 fresh/var（标识符表
  : 类型）/send 与 recv（可带 _N 编
  号，参数表非空）/claim（角色，断
  言类型，…）语句，语句以深度 0 的
  ';' 结尾、末尾缺 ';' 整份拒绝。至
  少一条 protocol 且至少一条发送/接
  收/断言；protocol/声明名同名不重、
  同一 protocol 内 role 名不重，空
  role 整份拒绝。// 与 /* */ 注释去
  掉，字符串原样保留且参与掩码切分；
  未闭合注释/字符串、括号不同类配
  平、未知头整份拒绝；不读外部文件。
- **正文口径**：首行「Scyther 协议
  文件名」（.spdl 无协议名保证，用文
  件名 stem），协议/角色/新鲜值/变
  量/发送/接收/断言/用户类型/哈希
  函数/秘密/常量/攻击者知识/逆密钥
  逐单元一行并带中文类别标签，原文
  折叠空白后保留（含结尾 ';' 与块括
  号行）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-spdl 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。
  行/字数封顶同 EasyCrypt（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示协议、块注释与无编号
send、GBK 编码、坏形拒绝、文件夹位置
与去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地址
与大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
