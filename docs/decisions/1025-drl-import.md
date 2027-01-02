# ADR-1025: Drools 规则 .drl 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Drools 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则族已认 Notation3 .n3
（ADR-1017）、RIF .rif
（ADR-1018）、CLIPS .clp
（ADR-1024），唯 Drools
规则引擎的 .drl 全路不
认——声明类型/查询/规则
只能改扩展名才进来，且按
纯文本收会把属性与括号原
样塞给跟打。格式事实：
.drl 是顶层构造文件：
package/import/global/
declare（trait/enum/
entry-point/window）/
function/query/rule，
规则带 salience/agenda-
group 等属性与 when/then
两侧，// 与 /* */ 注释。
有界分词 + 构造对账，零
新依赖，不执行任何规则、
不跟随 import。

## 决策

- **认的形**：.drl 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  未知顶层构造、未知或重复规则属性、
  when/then 缺失或两侧为空、同类构造
  （规则/查询/函数/声明）重名、declare
  无字段、字段缺冒号、括号/引号/注释
  不闭合、没有规则类构造（只有包/导
  入）整份拒绝，不按后缀猜。规则允
  许 extends 继承，声明允许 trait/
  enum/entry-point/window 形。
- **正文口径**：包/导入/单元/全局变量
  先行；声明渲染字段名与类型/默认值/
  字段注解，事件类注解（@role/
  @timestamp/@duration/@expires）随
  类型行；函数渲染参数/返回类型/函数
  体，查询渲染参数与模式，规则渲染
  属性（优先级/议程组/防循环等）、
  when 条件与 then 动作；动作只渲染
  不执行、不跟随 import 拉文件，字符
  串保留引号。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  drl 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有规则
  格式口径）。行/字数封顶同 CLIPS 规
  则（100000 行 / 16000000 字），词
  元/深度另封顶，文件封顶 64MiB，编
  码走 decode_local_text（GBK 照收）。

## 验证

新增守卫（构造/查询/规则、trait/
enum/继承、GBK 编码、坏形拒绝、文
件夹位置与去重、包内不递归、命令行
接受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见
提交信息。本阶段无可见界面变化（过
滤器后缀除外），无截图。
