# ADR-1072: VDM++ .vdmpp 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> VDM++ 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

VDM-SL .vdmsl 已认（ADR-1053），
其解析器明说 class/traces 等
VDM++ 关键字不是 .vdmsl 的定义
节，唯面向对象扩展 VDM++
（Vienna Development Method
++）规约 .vdmpp 全路不认——规约
文件只能改扩展名才进来。格式事
实：class Name [is subclass of
父类表] 头、end Name 收尾可多
类，类内 instance variables/
values/types/functions/
operations/sync/thread/traces
定义节节头单独成行，-- 行注释与
/* */ 块注释。有界构造级对账，
零新依赖，不调 VDM 工具、不验
证。只认专用扩展名 .vdmpp；未
知/不支持节头整份拒绝（不读外
部文件）。

## 决策

- **认的形**：.vdmpp 后缀（大小写两
  形，判定一律
  name.lower().endswith）。顶层
  只许 class 定义：类名不重、end
  名字须与类名一致且闭合、继承不
  许自己/父类不重、类内至少一
  节；节头只认 instance
  variables/values/types/
  functions/operations/sync/
  thread/traces 且单独成行，模
  块接口与 VDM-SL 状态节等不支持
  节头整份拒绝，实例变量/线程节
  至多一节、节体非空；节形对账
  （实例变量须冒号、values 须
  =、types 须 =/::、functions/
  operations 须 == 或 is not yet
  specified/is subclass
  responsibility、sync 须
  per/mutex、thread 须
  periodic/sporadic、traces 须
  冒号）。注释与字符串互不干扰地
  去掉/保留，未闭合整份拒绝；括
  号不同类配平、尾随残文整份拒
  绝；不读外部文件。
- **正文口径**：首行「VDM++ 规约 文件
  名」，类/实例变量/值/类型/函数/
  操作/同步/线程/测试轨迹逐节一
  行并带中文类别标签，结束行标
  「结束」，原文折叠空白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-vdmpp 缓存进同
  一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有形
  式化格式口径）。行/字数封顶同
  MSC（100000 行 / 16000000
  字），文件封顶 64MiB，编码走
  decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示类、继承与线程与
第二类、GBK 编码、坏形拒绝、文
件夹位置与去重、包内不递归、命
令行接受/坏文件/封顶、对话框过
滤器与展开、桥接导入地址与大写
后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。
本阶段无可见界面变化（过滤器后
缀除外），无截图。
