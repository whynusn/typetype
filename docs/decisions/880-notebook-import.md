# ADR-880: .ipynb 笔记本抽单元正文导入

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 分类单点
> _expand_notebook + cli_args/bridge 承接
> 面。无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话框过
> 滤器加 *.ipynb。

## 盘点结论

导入线把文件夹（ADR-858）、.zip/tar 家族
（865/866）、单文件压缩（868）、文件夹内
压缩包（869）、.epub 电子书（870）、办公
文档（871/875）、网页/RTF（872）、.pdf
（873）、字幕（874）、歌词/表格（876）、
邮件（877）、.fb2 电子书（878）、网页存档
（879）全认了，唯独 Jupyter 笔记本 .ipynb
全路不认——探针实证合法 .ipynb 顶层与文件
夹分类均回 []。课程/教程笔记本（国内高校
与培训机构发讲义的常见形态）只能先在
Jupyter 里逐单元复制粘贴，改扩展名当 txt
又会把 JSON 结构、base64 图片输出一起打
进去。笔记本是 JSON 容器，stdlib 有界
JSON 解析单点 bounded_json_loads 零依赖
即可只抽单元正文，不新增依赖。

## 决策

- **抽单个 txt**：单元正文抽成单个纯文
  本 .txt（文件名取原文件主干）落临时缓
  存 typetype-import-notebook（路径+
  mtime+大小作键、7 天自清、64MiB 封
  顶，与压缩包/电子书/办公文档/字幕/歌
  词/表格/邮件/FictionBook/网页存档同口
  径），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。抽出文
  字量封顶 1600 万字符（同 PDF/FB2/网页
  存档口径，超限只取前部），单元数封顶
  10000（同邮件部件口径）。
- **只抽单元源码与文本输出**：markdown/
  code/raw 单元按序抽源码（str 与
  list[str] 两形同认；代码缩进保留、只去
  行尾空白，空行不进）；code 单元后跟其
  文本输出——stream 取 text、
  execute_result/display_data 只取
  text/plain、error 只取 ename: evalue
  （traceback 带 ANSI 与框架噪声不进，
  输出里的 ANSI 序列剥掉）。图片/HTML
  输出、markdown 附件（base64 图片）、
  kernelspec 等元数据不进正文；
  metadata.title 在场且与首行不重复时作
  首行。nbformat 3 同认：worksheets[]
  .cells、heading 单元按 level 补 #
  前缀同 markdown 标题形、code 源码取
  input、pyout 取 text、pyerr 同 error
  口径。编码走 decode_local_text 本地文
  本单点（规范是 UTF-8，GBK 另存的也能
  救），JSON 解析走 bounded_json_loads
  有界单点（深度/体量封顶同本地 JSON
  面）。
- **坏文件承接**：无 cells/worksheets 的
  不是笔记本（改扩展名的普通 JSON 不冒
  充，快照 .json 走自己的路）、无单元/
  只有图片输出、无正文、损坏一律回空，
  调用方按空包口径承接（拖放拒绝、命令
  行明说退出 2、对话框空预览对）；文件
  夹内坏文件静默跳过不拖垮同夹。
- **全路同口径**：顶层拖放/粘贴/命令行/
  单实例转发、文本导入对话框（过滤器加
  *.ipynb、只取 text 类不串字体/快照上
  下文）、文件夹内成员（抽出文本占原文
  件在夹内排序中的位置）都认；命令行直
  给至多 20 个、坏文件明说退出 2，usage
  同步。压缩包内的 .ipynb 是嵌套容器，
  同嵌套压缩包先例不递归。

## 已知局限

- markdown 标记（#、** 等）原样保留，同
  .md 直导入口径，不做渲染剥离。
- 单元之间不加分隔行（R2 不添文字）：
  相邻单元正文直接相接，靠原有标题行分
  段。
- 预览路径显示缓存路径，同 ADR-865 已
  知局限。

## 验证

- 目标测试 tests/test_adr880_notebook_
  import.py 14 则：markdown/code/raw 序
  与代码缩进、文本输出进而图片/HTML 输
  出不进、error 只取 ename: evalue 与
  ANSI 剥离、附件与元数据不进、标题首
  行与去重、nbformat 3 全形、GBK 编
  码、文件夹内占位与坏文件不拖垮同夹、
  坏/空/不存在回空、文件夹加同文件去
  重、包内不递归、命令行接受/坏文件退
  出 2/21 个封顶明说、文本对话框过滤器
  与展开、桥接转发认笔记本；网页存档目
  标测试同跑无回归。
- 全量分片与空基线比对见提交信息；本阶
  段无可见界面变化（承接面见
  ADR-856/857/865）。
