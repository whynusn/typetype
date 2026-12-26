# ADR-1032: Alloy 规约 .als 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Alloy 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则/约束族已认 Notation3 .n3（ADR-1017）、
RIF .rif（ADR-1018）、CLIPS .clp（ADR-1024）、
Drools .drl（ADR-1025）、Prolog .prolog
（ADR-1026）、MiniZinc .mzn（ADR-1027）、
ASP .lp（ADR-1028）、SMT-LIB .smt2
（ADR-1029）、TPTP .tptp（ADR-1030）、TLA+
.tla（ADR-1031），唯 Alloy 形式化规约的 .als
全路不认——规约只能改扩展名才进来，且按纯文
本收会把注释原样塞给跟打。格式事实：.als 是
module/open/sig/enum/fact/pred/fun/assert/
run/check 顶层单元，// 与 -- 行注释、/* */
块注释，无字符串字面量。有界单元级对账，零新
依赖，不做模型查找、不调 Analyzer、不跟
open 去读外部模块。只认专用扩展名 .als。

## 决策

- **认的形**：.als 后缀（大小写两形，判定
  一律 name.lower().endswith）。未知顶层单
  元、module 不在首位、声明形不符、字段/参
  数声明缺冒号、枚举成员不符、run/check 作
  用域形不符、括号/注释不闭合、含字符串字
  面量、没有任何 sig/enum/fact/pred/fun/
  assert 整份拒绝，不按后缀猜。同一名字多次
  出现是常态，不查重复声明。
- **正文口径**：各顶层单元逐条折成一行并带
  中文类别标签（打开/签名/枚举/事实/
  谓词/函数/断言/运行/检查），sig 追加事实
  块挂在签名单元下同行渲染；注释去掉。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  als 缓存进同一文本预览队列。命令行至多
  20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 TLA+ 规约（100000
  行 / 16000000 字），文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（家庭规约、打开/枚举/函数/断言/
追加事实、GBK 编码、坏形拒绝、文件夹位置
与去重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导入地址与大
写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行与全
量分片结果见提交信息。本阶段无可见界面变
化（过滤器后缀除外），无截图。
