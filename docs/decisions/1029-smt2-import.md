# ADR-1029: SMT-LIB 约束问题 .smt2 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SMT-LIB 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则/约束族已认
Notation3 .n3
（ADR-1017）、RIF .rif
（ADR-1018）、CLIPS .clp
（ADR-1024）、Drools .drl
（ADR-1025）、Prolog
.prolog（ADR-1026）、
MiniZinc .mzn
（ADR-1027）、ASP .lp
（ADR-1028），唯
SMT-LIB 2.x 约束求解问
题的 .smt2 全路不认——
声明/断言只能改扩展名
才进来，且按纯文本收会
把注释原样塞给跟打。格
式事实：.smt2 是括号命
令文件，顶层一串命令
（set-logic/set-option/
set-info/declare-sort/
define-sort/declare-
const/declare-fun/
define-fun/define-fun-
rec/define-funs-rec/
declare-datatype(s)/
assert/maximize/
minimize/check-sat/
check-sat-assuming/
get-*/push/pop/reset/
reset-assertions/echo/
exit），; 行注释，字符
串双写引号转义，| | 引
符号，: 关键字，#x/#b
数同形。有界分词 + 命令
对账，零新依赖，不求解
任何问题、不调求解器。
只认专用扩展名 .smt2：
.smt 是旧版 SMT-LIB 1
且与其他格式同名冲突
多，不认。

## 决策

- **认的形**：.smt2 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层裸原子、未知命令、逻辑名非单个
  符号、常量声明缺名或类型、函数声明
  参数表非括号或参数类型不符、断言/
  优化目标非单个项、无参命令带参、
  echo 非单个字符串、push/pop 非可
  选数字、选项/信息缺关键字、括号/引
  号/引符号不闭合、没有 assert/
  maximize/minimize（只有声明/检
  查）整份拒绝，不按后缀猜。同一符号
  多次声明是常态，不查重名。
- **正文口径**：二十九类命令逐条渲染
  并带中文类别标签；断言与优化目标只
  渲染不求解，量词/let/标注项同形渲
  染，字符串与引符号原样保留。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  smt2 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有规则
  格式口径）。行/字数封顶同 ASP 程序
  （100000 行 / 16000000 字），词
  元/深度另封顶，文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（声明/断言/检查、数据类型
与定义优化、GBK 编码、坏形拒绝、文
件夹位置与去重、包内不递归、命令行
接受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见提
交信息。本阶段无可见界面变化（过滤
器后缀除外），无截图。
