# ADR-1039: Coq 证明 .v 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Coq 展开 + cli_args/bridge 承接面。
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
（ADR-1037）、Lean .lean（ADR-1038），唯
Coq 定理证明器的源文件 .v 全路不认——证
明文件只能改扩展名才进来，且按纯文本收会
把注释原样塞给跟打。格式事实：.v 是
Require Import、Definition/Fixpoint/
Inductive/Record、Theorem/Lemma +
Proof … Qed、Module/Section … End
等以句点结尾的 vernacular 句子，(* *)
注释可嵌套；限定名里的点不跟空白、句子
结尾的点跟空白或文末，分句按此对账。
Require 引用外部模块不跟随、只渲染本文件
句子。有界构造级对账，零新依赖，不调
Coq、不求值。只认专用扩展名 .v；同后缀
的 Verilog 形（module/endmodule 小写）
不在口径内，未知句子整份拒绝，不会误收。

## 决策

- **认的形**：.v 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  句子、声明形不符、括号不闭合、定理陈述
  后无证明、证明未收尾、证明内再开声明、
  Module/Section 不配平、没有定义、重名
  整份拒绝，不按后缀猜。修饰词（Local/
  Global/Private/Polymorphic/Program/
  Fail 等）与 #[...] 属性可叠在声明词
  前；Instance 可匿名；Parameter/
  Variable/Hypothesis 可多名一并声明。
- **正文口径**：各句子逐条折成一行并带中文
  类别标签（导入/定义/不动点/归纳类型/
  记录/类型类/实例/定理/引理/示例/公理/
  参数/变量/模块/节/结束/记号/选项/作用
  域等），证明内的策略句子逐条标「策略步
  骤」，Proof/Qed 标「证明/证毕」；注释
  去掉，字符串原样保留，句末句点保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  coq 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Lean 证明（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（模块证明、记录/类型类/实例与
选项、GBK 编码、坏形拒绝含 Verilog 形、
文件夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展开、桥
接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段无可
见界面变化（过滤器后缀除外），无截图。
