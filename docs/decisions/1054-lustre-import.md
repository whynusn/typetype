# ADR-1054: Lustre 程序 .lus 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Lustre 展开 + cli_args/bridge 承接面。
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
（ADR-1053），唯 Lustre 同步数据流程序
.lus 全路不认——程序文件只能改扩展名才
进来，且按纯文本收会把注释原样塞给跟
打。格式事实：.lus 顶层是 type/const
声明与 node/function 定义（extern 只
有头），node/function 头为 Name(参数)
returns (输出);其后可选 var 局部声明，
let 方程组以 tel 收尾；-- 行注释与
/* */ 块注释，本体没有字符串字面量。有
界构造级对账，零新依赖，不调 Lustre 编
译器、不验证。只认专用扩展名 .lus；
include/package 不是本口径，明确不认
且不跟外部文件，未知顶层同样整份拒绝。

## 决策

- **认的形**：.lus 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  type/const 段首段带关键字、续段是
  名字 (=|:) ...;（struct/enum 花括
  号内分号不切段），const 每段须有
  =；node/function 头须 Name(参数)
  returns (输出);，参数可空、输出非
  空，每段声明须 名字[,名字...] :
  类型；extern 只收头。其后可选 var
  局部声明组（每段同声明形、分号收
  尾），let 方程组以 tel 收尾（tel
  后可带分号）：方程逐分号段非空，
  assert 段体非空，其余须单个 =
  且左值是名字、_ 或名字元组，至少
  一条真方程。没有 node/function 定
  义、顶层重名、括号 ()/[]/{} 不配
  平、双引号出现整份拒绝。
- **正文口径**：首行「Lustre 程序」，
  各顶层单元逐条折成一行并带中文类
  别标签（类型/常量/节点/函数/外部
  节点/外部函数）；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-lustre 缓存进同一文
  本预览队列。命令行至多 20 个、坏文
  件明说退出 2、usage 同步。压缩包内
  成员不递归（同既有形式化格式口
  径）。行/字数封顶同 VDM-SL
  （100000 行 / 16000000 字），文件
  封顶 64MiB，编码走
  decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序与全顶层单元、分组声
明/struct/元组方程、无局部声明与 _ 左
值、GBK 编码、坏形拒绝、文件夹位置与
去重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导入地址与
大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界
面变化（过滤器后缀除外），无截图。
