# ADR-1037: CSP 规约 .csp 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CSP 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则/约束族已认 Notation3 .n3（ADR-1017）、
RIF .rif（ADR-1018）、CLIPS .clp
（ADR-1024）、Drools .drl（ADR-1025）、
Prolog .prolog（ADR-1026）、MiniZinc .mzn
（ADR-1027）、ASP .lp（ADR-1028）、SMT-LIB
.smt2（ADR-1029）、TPTP .tptp
（ADR-1030）、TLA+ .tla（ADR-1031）、Alloy
.als（ADR-1032）、Promela .pml
（ADR-1033）、NuSMV .smv（ADR-1034）、
PRISM .prism（ADR-1035）、mCRL2 .mcrl2
（ADR-1036），唯 CSP 进程代数（FDR 的
CSPm 方言）的规约 .csp 全路不认——规约只
能改扩展名才进来，且按纯文本收会把注释原样
塞给跟打。格式事实：.csp 是 channel 通道、
datatype/nametype/subtype 类型、进程与函数
定义（模式方程可同名多条）、assert 断言
（精化 [T=/[F=/[FD= 与 :[deadlock free]
等性质断言）、transparent/external/print
声明，-- 行注释与 {- -} 块注释；声明间没
有分号，顶层声明顶格、续行缩进是排版惯例，
分段按此对账。include 引用外部文件不跟随、
整份拒绝，不抽半份。有界构造级对账，零新
依赖，不调 FDR、不求值。只认专用扩展名
.csp。

## 决策

- **认的形**：.csp 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知声明、
  声明/定义/断言形不符、括号不闭合、没有
  定义、重名声明（模式方程同名除外）、
  include 整份拒绝，不按后缀猜。
- **正文口径**：各声明逐条折成一行并带中文
  类别标签（通道/数据类型/命名类型/子类
  型/透明/外部/断言/输出/定义）；注释去
  掉，字符串原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  csp 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 mCRL2 规约（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（交通灯规约、选择/并行/let/复制
选择、GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量分片结果见提
交信息。本阶段无可见界面变化（过滤器后缀
除外），无截图。
