# ADR-1044: F* 程序 .fst 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> F* 展开 + cli_args/bridge 承接面。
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
（ADR-1043），唯 F* 验证语言的程序文件
.fst 全路不认——程序文件只能改扩展名才进
来，且按纯文本收会把注释原样塞给跟打。格
式事实：.fst 顶层声明有 module/open/
friend、type、let/let rec、val、assume、
exception、new_effect/effect、class/
instance，private/abstract/unfold/noeq
等修饰与 [@@ ...] 属性可前置，
#set-options 等指令行，(* *) 块注释可嵌
套、// 行注释，字符串与字符字面量是原文
载体。open 引用外部模块不跟随、只渲染本
文件声明。有界构造级对账，零新依赖，不调
F*、不验证。只认专用扩展名 .fst（.fsti
接口文件不在口径内）。

## 决策

- **认的形**：.fst 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  声明、声明形不符、括号不闭合、没有定
  义、重名整份拒绝，不按后缀猜。顶层声明
  须顶格、续行缩进或以 and/| 顶格续接；
  属性独占一行与下一声明并成同一单元；
  module/open/friend 须为大写点分名，
  type 须有小写名（有 = 时右侧非空），
  let/let rec 须有 = 与非空体（and 互递
  归名同对账），val/assume 须有类型，
  exception 须有大写名，class/instance
  须有 =。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（模块/打开/友元/类型/定义/声
  明/假设/异常/效应/类/实例/选项）；注释
  去掉，字符串与字符字面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  fstar 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Dafny 程序（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序、打开/类/属性/指令、
GBK 编码、坏形拒绝、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话框
过滤器与展开、桥接导入地址与大写后缀）。
目标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
