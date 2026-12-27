# ADR-1055: UPPAAL 模型 .xta 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> UPPAAL 展开 + cli_args/bridge 承接面。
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
（ADR-1053）、Lustre .lus（ADR-1054），
唯 UPPAAL 时间自动机模型 .xta 全路不
认——模型文件只能改扩展名才进来，且按
纯文本收会把注释原样塞给跟打。格式事
实：.xta 顶层是 clock/chan/int/bool
等声明、typedef、function 定义、
process 模板（state/branchpoint/
init/trans 四节）、实例声明与 system
组合；// 行注释与 /* */ 块注释，本体
没有字符串字面量。有界构造级对账，零
新依赖，不调 UPPAAL 验证器、不验证。
只认专用扩展名 .xta；查询文件 .q 不在
本口径，未知顶层整份拒绝。

## 决策

- **认的形**：.xta 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层声明须以 clock/chan/int/bool/
  double/const/urgent/broadcast/
  scalarset/meta 起头且名字表非空；
  typedef（含 struct）须有类型名；
  function 头须 类型 名字(参数) 且非
  void 体须有 return；process 头须
  名字(参数)，体内逐顶层分号段对账：
  state/branchpoint 名字不重、init
  恰一且指向已声明状态、trans 逐项
  须 源 -> 目标 且两端已声明、至少一
  状态一迁移，本地声明同顶层声明形；
  实例须 名字 = 模板(参数);；system
  恰一且名字表非空。没有 process 或
  system、顶层重名、括号 ()/[]/{}
  不配平、双引号出现整份拒绝。
- **正文口径**：首行「UPPAAL 模型」，
  各顶层单元逐条折成一行并带中文类
  别标签（声明/类型/函数/进程/实
  例/系统/优先级）；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-xta 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Lustre
  （100000 行 / 16000000 字），文件
  封顶 64MiB，编码走
  decode_local_text（GBK 照收）。

## 验证

新增守卫（演示模型与全顶层单元、
struct/branchpoint/带参进程、GBK 编
码、坏形拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封顶、对话
框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
