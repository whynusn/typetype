# ADR-1078: SysML .sysml 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SysML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

AADL .aadl（ADR-1077）已认，
唯同族的 OMG SysML v2 文本记
法 .sysml 全路不认——模型文件
只能改扩展名才进来。格式事
实：package Name { … } 内
part/attribute/item/port/
action/state/requirement 等
def 定义与 usage 用法、
import/alias/doc/comment，
可见性与 abstract/variation/
in/out/ref 前缀，// 与
/* */ 注释（doc/comment 正文
保留）、双引号字符串。有界构
造级对账，零新依赖，不调
SysML 工具、不验证。只认专用
扩展名 .sysml；形不符整份拒
绝（不读外部文件）。

## 决策

- **认的形**：.sysml 后缀（大小写两
  形，判定一律
  name.lower().endswith）。顶层
  只许 package 且至少一份、包
  非空，同级成员名不重、不用关
  键字，def/package/alias 须有
  名，import 须带限定路径，
  enum def 内裸枚举值认，嵌套
  深度封顶 32；注释去掉（doc/
  comment 正文保留）、字符串保
  留；括号不同类配平、未闭合字
  符串/块注释/花括号、未知成员
  类别、尾随残文整份拒绝；不读
  外部文件。
- **正文口径**：首行「SysML 模型
  文件名」，包与成员逐个一行头
  并带中文类别标签、按嵌套深度
  缩进，结束行标「结束」，原文
  折叠空白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-sysml 缓存进同
  一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形
  式化格式口径）。行/字数封顶同
  AADL（100000 行 / 16000000
  字），文件封顶 64MiB，编码走
  decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示模型、类别/枚
举/别名/注释、GBK 编码、坏形
拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接
导入地址与大写后缀）。目标与
相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量
分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除
外），无截图。
