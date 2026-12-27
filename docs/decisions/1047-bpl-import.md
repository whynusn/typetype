# ADR-1047: Boogie 程序 .bpl 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Boogie 展开 + cli_args/bridge 承接面。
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
（ADR-1046），唯 Boogie 中间验证语言的程
序文件 .bpl 全路不认——程序文件只能改扩展
名才进来，且按纯文本收会把注释原样塞给跟
打。格式事实：.bpl 是顶层声明序列，声明
有 type/const/var/function/axiom/
procedure/implementation，procedure 后
跟 requires/ensures/modifies 规格（分号
分隔、归过程同段），{:...} 属性，// 与
/* */ 注释，字符串字面量是原文载体。有界
构造级对账，零新依赖，不调 Boogie、不验
证。只认专用扩展名 .bpl。

## 决策

- **认的形**：.bpl 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知声
  明、声明形不符、括号不闭合、规格形不
  符、没有定义、重名整份拒绝，不按后缀
  猜。声明以顶层声明关键字分段，
  function/procedure/implementation 的
  体花括号闭合切段（{:...} 属性花括号不
  算体），无体声明须以分号收尾；
  type 的 = 右侧须非空，const/var 须有类
  型，function 须有参数表与返回类型，
  axiom 须有正文，procedure 规格只许
  requires/ensures/modifies（free 同
  口径），implementation 须有体且同名过
  程是配对、其余重名拒绝。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（类型/常量/变量/函数/公理/过
  程/实现）；注释去掉，字符串字面量原样
  保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  bpl 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 PVS 理论（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序、规格/实现/属性、GBK
编码、坏形拒绝、文件夹位置与去重、包内不
递归、命令行接受/坏文件/封顶、对话框过滤
器与展开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR 索
引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
