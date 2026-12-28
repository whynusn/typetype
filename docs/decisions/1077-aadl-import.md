# ADR-1077: AADL .aadl 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> AADL 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

RAISE .rsl（ADR-1076）已认，
唯同族的 SAE AADL 架构描述
.aadl 全路不认——架构文件只能
改扩展名才进来。格式事实：
package Name public/private
节内 with/renames/附注库与组
件声明（system/process/
thread/data/device/bus/
memory/processor/abstract/
feature group 等类别，可带
implementation 与 extends），
或 property set Name is …
applies to … end Name;，-- 行
注释、双引号字符串。有界构造
级对账，零新依赖，不调 AADL
工具、不验证。只认专用扩展名
.aadl；形不符整份拒绝（不读
外部文件）。

## 决策

- **认的形**：.aadl 后缀（大小写两
  形，判定一律
  name.lower().endswith）。顶层
  只许包/属性集且至少一份，包
  须有公开/私有节（序固定、不
  重）且至少一组件，单元名不
  重、不用关键字，组件体非空时
  须以节关键字（features/
  subcomponents/connections/
  flows/modes/properties/
  prototypes/calls/annex）开
  头，end 名须与声明名一致，属
  性集体须含 applies to；注释
  去掉、字符串保留；括号不同类
  配平、未闭合字符串、end 缺失
  或错名、尾随残文整份拒绝；不
  读外部文件。
- **正文口径**：首行「AADL 架构
  文件名」，包/节/引用/重命名/
  附注/组件/属性集逐单元一行头
  并带中文类别标签，定义一行，
  结束行标「结束」，原文折叠空
  白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-aadl 缓存进同
  一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形
  式化格式口径）。行/字数封顶同
  RAISE（100000 行 / 16000000
  字），文件封顶 64MiB，编码走
  decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示架构、属性集与
类别/附注库/限定包名、GBK 编
码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/
坏文件/封顶、对话框过滤器与
展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/
动态执行与全量分片结果见提交
信息。本阶段无可见界面变化
（过滤器后缀除外），无截图。
