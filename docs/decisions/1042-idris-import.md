# ADR-1042: Idris 程序 .idr 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Idris 展开 + cli_args/bridge 承接面。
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
（ADR-1040）、Agda .agda（ADR-1041），唯
Idris / Idris 2 的模块文件 .idr 全路不
认——程序文件只能改扩展名才进来，且按纯文
本收会把注释原样塞给跟打。格式事实：.idr
可选 module 名头（无 where），中间是
import、data/record/interface/
implementation、namespace/mutual/
parameters 块、% 指令、infixl 等结合
性、签名 name : Type 与定义子句（where/
守卫续行缩进）等顶层声明，-- 与 ||| 行注
释、{- -} 块注释可嵌套，字符串是原文载
体。import 引用外部模块不跟随、只渲染本
文件声明。有界构造级对账，零新依赖，不调
Idris、不求值。只认专用扩展名 .idr
（.lidr 是 literate 形，不认）。

## 决策

- **认的形**：.idr 后缀（大小写两形，判定
  一律 name.lower().endswith）。模块头形不
  符（带 where、模块头不在首位、重复）、未
  知顶层声明、声明形不符、括号不闭合、没
  有定义、重名整份拒绝，不按后缀猜。顶层
  声明须顶格、续行须缩进；public export/
  private/total/partial/covering 可作前
  缀；% 指令须指令词在白名单内；定义子句
  允许无先行签名（Idris 本形），首次出现即
  登记。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（模块/导入/数据/记录/接口/实
  现/命名空间/互递归/参数/指令/中缀/前
  缀/后缀/语法/签名/定义）；注释去掉，字
  符串原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  idris 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Agda 证明（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序、记录/接口/算子、GBK
编码、坏形拒绝、文件夹位置与去重、包内不
递归、命令行接受/坏文件/封顶、对话框过滤
器与展开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR 索引/
分层/动态执行与全量分片结果见提交信息。
本阶段无可见界面变化（过滤器后缀除外），
无截图。
