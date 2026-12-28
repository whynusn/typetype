# ADR-1068: TTCN-3 .ttcn3 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> TTCN-3 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

形式化族已认至 DiVinE .dve
（ADR-1067），唯 TTCN-3 测试规约
.ttcn3 全路不认——模块文件只能改
扩展名才进来。格式事实：单个
module 包裹 import/group/type/
const/template/function/altstep/
testcase/control 等顶层定义，//
与 /* */ 注释。有界构造级对账，
零新依赖，不编译、不执行测试。只
认专用扩展名 .ttcn3；未知定义头
整份拒绝（import 只渲染不跟随，
不读外部文件）。

## 决策

- **认的形**：.ttcn3 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  须单个 module 包裹（可带 language
  子句、模块后 with 属性块），内层
  定义按深度 0 的分号或收尾花括号
  切分（} 后 with 属性块并入本单
  元），定义头只认 import/group/
  type/const/template/function/
  altstep/testcase/control/external/
  signature/modulepar；import 须
  from 模块名，template 须带 :=，
  function/altstep/testcase/signature
  须带名字与参数表，定义名不重；须
  有至少两个定义且含实质定义（类型/
  模板/函数/备选步/测试用例/控制）。
  注释与字符串/位串字面量互不干扰
  地去掉/保留，未闭合整份拒绝；括
  号不同类配平、未知头、尾随残文整
  份拒绝；不读外部文件。
- **正文口径**：首行「TTCN-3 模块 文
  件名」，次行模块名，导入/分组/类
  型/常量/模板/函数/备选步/测试用
  例/控制等逐定义一行并带中文类别
  标签，原文折叠空白后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-ttcn3 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。行/
  字数封顶同 DiVinE（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示模块、仅类型与控制、
GBK 编码、坏形拒绝、文件夹位置与去
重、包内不递归、命令行接受/坏文件/
封顶、对话框过滤器与展开、桥接导入
地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动
态执行与全量分片结果见提交信息。本
阶段无可见界面变化（过滤器后缀除
外），无截图。
