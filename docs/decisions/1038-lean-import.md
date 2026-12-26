# ADR-1038: Lean 证明 .lean 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Lean 展开 + cli_args/bridge 承接面。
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
（ADR-1037），唯 Lean 4 定理证明器的源
文件 .lean 全路不认——证明文件只能改扩展
名才进来，且按纯文本收会把注释原样塞给跟
打。格式事实：.lean 是 import、def/
theorem/lemma/example、inductive/
structure/class/instance、namespace/
section/end、variable/open/set_option
等顶层声明，-- 行注释与 /- -/ 块注释
（可嵌套）；声明间没有分号，顶层声明顶
格、续行缩进是排版惯例（| 构造子/方程行
与 deriving 行可顶格续接），分段按此对
账。import 引用外部模块不跟随、只渲染本
文件声明。有界构造级对账，零新依赖，不调
Lean、不求值。只认专用扩展名 .lean。

## 决策

- **认的形**：.lean 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  声明、声明形不符、括号不闭合、没有定
  义、namespace/section 不配平、重名
  整份拒绝，不按后缀猜。修饰词（private/
  protected/noncomputable/partial/
  unsafe/scoped/local）与 @[...] 属性
  可叠在声明词前；instance 可匿名。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（导入/定义/定理/引理/示例/归
  纳类型/结构/类型类/实例/缩写/公理/命
  名空间/节/结束/变量/打开/选项等）；注
  释去掉，字符串原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  lean 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 CSP 规约（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（命名空间证明、结构/类型类/实例
与选项、GBK 编码、坏形拒绝、文件夹位置
与去重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入地址与
大写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与
全量分片结果见提交信息。本阶段无可见界面
变化（过滤器后缀除外），无截图。
