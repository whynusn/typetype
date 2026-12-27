# ADR-1045: ATS 程序 .dats 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> ATS 展开 + cli_args/bridge 承接面。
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
（ADR-1043）、F* .fst（ADR-1044），唯 ATS
依赖类型语言的动态程序文件 .dats 全路不
认——程序文件只能改扩展名才进来，且按纯文
本收会把注释原样塞给跟打。格式事实：.dats
顶层声明有 staload/dynload、#include 等
预处理指令、typedef/abstype/datatype 等
类型声明、fun/fn、val/var、implement、
macdef、sortdef/datasort、stacst/stadef、
praxi、assume、exception、symintr/
overload 与 infix 等结合性声明，extern/
static/inline 可前置，(* *) 块注释可嵌
套、/* */ 块注释、// 行注释，字符串与字
符字面量是原文载体。staload 引用外部文件
不跟随、只渲染本文件声明。有界构造级对
账，零新依赖，不调 ATS、不验证。只认专用
扩展名 .dats（.sats 接口文件不在口径
内）。

## 决策

- **认的形**：.dats 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  声明、声明形不符、括号不闭合、没有定
  义、重名整份拒绝，不按后缀猜。顶层声明
  须顶格、续行缩进或以 and/| 顶格续接，
  local 块的 in/end 顶格续接且块整体折成
  一条；staload/dynload 须为（可带绑定名
  的）字符串路径，#include 须为字符串路
  径，类型声明须有小写名（有 = 时右侧非
  空），fun/fn/val/var/implement/macdef
  等须有 = 与非空体（extern 声明可只有类
  型），exception 须有大写名，stacst/
  praxi 须有类型。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（指令/加载/类型/定义/变量/实
  现/宏/类别/静态定义/静态常量/公理/假
  设/异常/符号/重载/结合性/局部）；注释去
  掉，字符串与字符字面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  ats 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 F* 程序（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序、extern/implement/
local/指令、GBK 编码、坏形拒绝、文件夹位
置与去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地址与
大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
