# ADR-1073: LOTOS .lotos 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> LOTOS 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

SDL .sdl（ADR-1070）与 MSC
.msc（ADR-1071）已认，唯同族的
LOTOS（Language Of Temporal
Ordering Specification，ISO
8807 形式描述技术）规约 .lotos
全路不认——规约文件只能改扩展名
才进来。格式事实：specification
Name [门表] : 功能 := 行为
[where 定义] endspec、type
Name is … endtype（ACT ONE
数据类型，sorts/opns/eqns 节与
library … endlib 引入）、
process Name [门表] (值参) :
功能 := 行为 [where 定义]
endproc，功能只认 noexit/exit/
exit (类表)，(* *) 注释可嵌
套、无字符串字面量。有界构造级
对账，零新依赖，不调 LOTOS 工
具、不验证。只认专用扩展名
.lotos；形不符整份拒绝（不读外
部文件）。

## 决策

- **认的形**：.lotos 后缀（大小写两
  形，判定一律
  name.lower().endswith）。顶层
  只许 specification（至多一
  份）/type/process 单元，
  where 内只许 type/process；
  单元名不重、不用关键字，门表非
  空不重、值参须带类、exit 类表
  非空；行为非空、不以分号收尾、
  不含单元关键字；类型须 is 开
  头且含 sorts/opns/eqns/
  formalsorts/formalopns/
  formaleqns/renamedby/
  actualizedby/library 之一，
  library 引入只许类名表；注释
  嵌套去掉、未闭合或游离 *) 整
  份拒绝；括号不同类配平、end
  种类对不上或未闭合、尾随残文整
  份拒绝；不读外部文件。
- **正文口径**：首行「LOTOS 规约 文件
  名」，规约/类型/进程逐单元一
  行头并带中文类别标签，行为/定
  义各一行，结束行标「结束」，
  原文折叠空白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-lotos 缓存进同
  一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形
  式化格式口径）。行/字数封顶同
  VDM++（100000 行 / 16000000
  字），文件封顶 64MiB，编码走
  decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示规约、exit 与嵌
套注释与独立单元、GBK 编码、坏
形拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接导
入地址与大写后缀）。目标与相关
回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结
果见提交信息。本阶段无可见界面
变化（过滤器后缀除外），无截
图。
