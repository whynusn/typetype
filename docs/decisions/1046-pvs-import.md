# ADR-1046: PVS 理论 .pvs 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> PVS 展开 + cli_args/bridge 承接面。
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
.dats（ADR-1045），唯 PVS 定理证明器的理
论文件 .pvs 全路不认——理论文件只能改扩展
名才进来，且按纯文本收会把注释原样塞给跟
打。格式事实：.pvs 以 name: THEORY BEGIN
... END name 包住声明，声明有 IMPORTING、
TYPE/DATATYPE/CODATATYPE、VAR、
ASSUMING/ASSUMPTION、AXIOM/LEMMA/
THEOREM 等公式、带类型与 = 的定义
（RECURSIVE/MACRO 同口径）、只有类型的声
明、JUDGEMENT、CONVERSION/
AUTO_REWRITE 与 EXPORTING，% 行注释，
字符串字面量是原文载体，关键字大小写不敏
感。IMPORTING 引用外部理论不跟随、只渲染
本文件声明。有界构造级对账，零新依赖，不
调 PVS、不验证。只认专用扩展名 .pvs。

## 决策

- **认的形**：.pvs 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知声
  明、声明形不符、括号不闭合、理论未闭
  合、没有定义、重名整份拒绝，不按后缀
  猜。声明以顶层分号分段，THEORY 的
  BEGIN 切理论头、ENDASSUMING 自成一
  段、理论 END name 切收尾段（datatype
  的 END name; 仍由分号切且尾名须与声明
  名一致）；ASSUMPTION 只在 ASSUMING 块
  内，块内不收其他声明；TYPE 的 = 右侧须
  非空，公式/JUDGEMENT 须有正文，
  RECURSIVE/MACRO/带类型定义须有 = 与非
  空体，VAR 须有类型，IMPORTING/
  CONVERSION 须有目标。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（理论/导入/类型/数据类型/余数
  据类型/变量/假设/公理/引理/定理/猜想/推
  论/命题/断言/义务/判断/宏/定义/声明/转
  换/重写/导出/结束）；注释去掉，字符串字
  面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  pvs 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 ATS 程序（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示理论、数据类型/假设/递归/导
出、GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
