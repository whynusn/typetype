# ADR-1040: Isabelle 证明 .thy 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Isabelle 展开 + cli_args/bridge 承接面。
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
.v（ADR-1039），唯 Isabelle/HOL 的 theory
文件 .thy 全路不认——证明文件只能改扩展名
才进来，且按纯文本收会把注释原样塞给跟打。
格式事实：.thy 以 theory 名 imports … begin
开头、end 收尾，中间是 definition/fun/
datatype/record、lemma/theorem + proof …
qed（或 by/apply … done）、locale/context/
instantiation … end 等顶层命令，(* *)
注释可嵌套，字符串与 \<open>…\<close>
cartouche 是原文载体。imports 引用外部
theory 不跟随、只渲染本文件命令。有界构造
级对账，零新依赖，不调 Isabelle、不求值。
只认专用扩展名 .thy。

## 决策

- **认的形**：.thy 后缀（大小写两形，判定
  一律 name.lower().endswith）。theory 头
  形不符（缺 imports/begin、导入名形不符）、
  未知顶层命令、声明形不符、括号不闭合、
  定理陈述后无证明、证明未收尾、证明内再
  开声明、locale/context/instantiation
  不配平、没有定义、重名整份拒绝，不按后
  缀猜。顶层命令须顶格、续行须缩进（|
  方程行可顶格续接）；lemma/theorem 可匿
  名（陈述串/shows/assumes/fixes 开头）；
  datatype 类型变量可在名前。
- **正文口径**：各命令逐条折成一行并带中文
  类别标签（理论/节/定义/函数/数据类型/
  记录/引理/定理/证明/证毕/区域设置/类型
  类/实例/上下文/记号/声明等）；注释去掉，
  字符串与 cartouche 原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  isabelle 缓存进同一文本预览队列。命令行
  至多 20 个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形式化格
  式口径）。行/字数封顶同 Coq 证明（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示证明、locale/记录/文本节、
GBK 编码、坏形拒绝、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话框
过滤器与展开、桥接导入地址与大写后缀）。
目标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
