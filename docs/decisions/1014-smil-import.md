# ADR-1014: SMIL 多媒体演示 .smil 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SMIL 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

W3C 侧已认 SCXML 状态图（ADR-1009）、
VoiceXML 语音应用（ADR-1010）、SRGS
语法（ADR-1011）、SSML 语音合成
（ADR-1012）与 EMMA 多模态标注
（ADR-1013），唯 SMIL 多媒体演示
.smil 全路不认——时序编排的媒体清
单只能在文本编辑器里逐行看。格式事
实：.smil 是 W3C SMIL（Synchronized
Multimedia Integration Language）多
媒体演示（smil 根，head 放 meta/
layout/transition，body 放 par/seq/
excl/switch/priorityClass 时序容器
与 audio/video/img/text 等媒体）。
有界 XML 扫描，零新依赖，不跟随外
部 src/href、不联网拉取、不运行
SMIL 播放引擎。

## 决策

- **认的形**：.smil 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对（只认无命名空间与
  SMIL 2.0/3.0 三个官方命名空间）、缺
  body 或 body 不止一个、媒体缺 src
  （text 可内联文字、brush 须
  color）、链接缺 href、时钟值
  （begin/end/dur/repeatCount/
  repeatDur）不对、fill/restart 不
  对、容器（并行/顺序/互斥/切换/优先
  组/链接）为空、未知 SMIL 元素、语法
  损坏整份拒绝，不按后缀猜。
- **正文口径**：题名（meta title）与版
  本作首行；元数据、区域、转场逐行；时
  序容器与链接逐行并带起止/时长/重复/
  填充/重演/语言/码率/区域标注，媒体逐
  行带文件名/替代文字/内联文字，动画逐
  行带属性/起止值。外部 src/href 只出
  文件名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  smil 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有 W3C 格式口
  径）。行/字数封顶同 EMMA（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有媒体内容不认**：只有根声明、head
  元数据或空容器、没有媒体/动画/链接/
  直接文字的文档整份拒绝，调用方按空包
  承接。

## 验证

新增守卫（并行/顺序/媒体/head、切换/
互斥/链接/画刷/无命名空间、动画/事件
时钟、GBK 编码、坏形拒绝、文件夹位置
与去重、包内不递归、命令行接受/坏文
件/封顶、对话框过滤器与展开、桥接导
入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段
无可见界面变化（过滤器后缀除外），无
截图。
