# ADR-1036: mCRL2 规约 .mcrl2 导入

> 日期：2026-12-27 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> mCRL2 展开 + cli_args/bridge 承接面。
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
PRISM .prism（ADR-1035），唯 mCRL2 进程
代数工具集的规约 .mcrl2 全路不认——规约只
能改扩展名才进来，且按纯文本收会把注释原样
塞给跟打。格式事实：.mcrl2 是 sort/cons/
map/var/eqn 数据段（struct 构造子与识别
子、函数/乘积类型、条件方程、eqn 内 var
声明）、act 动作段、glob 全局变量段、proc
进程段、init 初始进程，% 行注释。有界构造
级对账，零新依赖，不调 mCRL2、不求值。只
认专用扩展名 .mcrl2。

## 决策

- **认的形**：.mcrl2 后缀（大小写两形，判
  定一律 name.lower().endswith）。未知段、
  声明/方程/进程形不符、括号不闭合、没有
  进程段也没有 init、init 不在末尾或重复
  整份拒绝，不按后缀猜。同一名字多次出现
  是常态，不查重复声明。
- **正文口径**：各条目逐条折成一行并带中文
  类别标签（类型/构造子/映射/变量/方程/动
  作/全局变量/进程/初始进程）；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  mcrl2 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 PRISM 模型（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（交通灯规约、数据/全局/sum/allow、
GBK 编码、坏形拒绝、文件夹位置与去重、包
内不递归、命令行接受/坏文件/封顶、对话框
过滤器与展开、桥接导入地址与大写后缀）。
目标与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提交信
息。本阶段无可见界面变化（过滤器后缀除
外），无截图。
