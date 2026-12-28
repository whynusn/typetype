# ADR-1065: CryptoVerif .cv 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CryptoVerif 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

形式化族已认至 Alice & Bob .anb
（ADR-1064），唯 CryptoVerif 计算模型
安全协议证明脚本 .cv 全路不认——协议
文件只能改扩展名才进来。格式事实：
type/const/fun/reduc/equation/
channel/query/event/table/pred/let/
def/param/set/equiv/nounif/process
等声明以句点结尾，(* *) 注释可嵌套。
有界构造级对账，零新依赖，不调
CryptoVerif、不证明。只认专用扩展名
.cv；未知声明头整份拒绝（include 形
不读外部文件）。

## 决策

- **认的形**：.cv 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  声明按顶层句点切分（括号内句点不
  切），声明头只认上列十七类，具名
  声明（type/const/fun/channel/
  event/table/pred）须带名字；须有
  具名声明，且有查询或过程；过程至
  多一个且须在末尾。(* *) 注释嵌套
  去掉、未闭合整份拒绝；括号不同类
  配平、未知头、尾随残文整份拒绝；
  不读外部文件。
- **正文口径**：首行「CryptoVerif 模
  型 文件名」，声明/查询/过程逐单元
  一行并带中文类别标签，原文折叠空
  白后保留（含结尾句点）。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-cv 缓存进同一文本预
  览队列。命令行至多 20 个、坏文件明
  说退出 2、usage 同步。压缩包内成员
  不递归（同既有形式化格式口径）。行/
  字数封顶同 Alice & Bob（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示模型、仅查询无过程、
GBK 编码、坏形拒绝、文件夹位置与去重、
包内不递归、命令行接受/坏文件/封顶、
对话框过滤器与展开、桥接导入地址与大
写后缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态执行
与全量分片结果见提交信息。本阶段无可
见界面变化（过滤器后缀除外），无截图。
