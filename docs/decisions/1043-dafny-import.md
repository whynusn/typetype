# ADR-1043: Dafny 程序 .dfy 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Dafny 展开 + cli_args/bridge 承接面。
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
Idris .idr（ADR-1042），唯 Dafny 验证语
言的程序文件 .dfy 全路不认——程序文件只能
改扩展名才进来，且按纯文本收会把注释原样
塞给跟打。格式事实：.dfy 顶层声明有
module/import/include、class/trait、
datatype/codatatype、newtype/type、
const、function/predicate、lemma、
method、iterator，ghost/static/
abstract/opaque/twostate/least/greatest
作修饰、{:...} 属性可前置，规格子句
（requires/ensures/modifies/decreases
等）与函数体跟在声明头后，// 行注释、
/* */ 块注释可嵌套，字符串与字符字面量
是原文载体。import/include 引用外部文件
不跟随、只渲染本文件声明。有界构造级对
账，零新依赖，不调 Dafny、不验证。只认
专用扩展名 .dfy。

## 决策

- **认的形**：.dfy 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层
  声明、声明形不符、括号不闭合、没有定
  义、重名整份拒绝，不按后缀猜。顶层声明
  须顶格、续行缩进或在花括号内；属性独占
  一行与下一声明并成同一单元；module/
  class/trait 须有非空体，datatype/
  codatatype 须有构造子，function/
  predicate/lemma/method/iterator 须有
  参数表（function method 旧形同款）。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（模块/导入/包含/类/特质/数
  据/余数据/新类型/类型/常量/函数/谓词/
  引理/方法/迭代器）；注释去掉，字符串与
  字符字面量原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  dafny 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。压
  缩包内成员不递归（同既有形式化格式口
  径）。行/字数封顶同 Idris 程序（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（演示程序、模块/类/属性、GBK 编
码、坏形拒绝、文件夹位置与去重、包内不递
归、命令行接受/坏文件/封顶、对话框过滤器
与展开、桥接导入地址与大写后缀）。目标与
相关回归、ruff check/format、ADR 索引/分
层/动态执行与全量分片结果见提交信息。本阶
段无可见界面变化（过滤器后缀除外），无截
图。
