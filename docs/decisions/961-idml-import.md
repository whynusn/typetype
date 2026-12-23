# ADR-961: InDesign IDML 文档 .idml 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> IDML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加一个后缀。

## 盘点结论

导入线排版侧已认 Scribus
（ADR-956），绘图侧已认 Krita、
GIMP、KiCad、FreeCAD 与
Visio，唯 Adobe InDesign 的开
放交换包 .idml 全路不认——书
籍/杂志的故事正文只能在
InDesign 里逐框复制。本轮探针
实证 .idml 顶层分类回 []。格
式是 zip 容器装 XML 部件：
mimetype 定类、designmap.xml
索引跨页与故事、正文在
Stories/Story_*.xml，标准库
zipfile + ElementTree 有界解析
即可展开，不新增依赖。只读本
地文件、不联网（零服务器铁
律）。

## 决策

- **认的形**：.idml 后缀（大小
  写两形，判定一律
  name.lower().endswith），只认
  mimetype 定类
  （application/vnd.adobe.
  indesign-idml-package）+
  designmap.xml 根 Document +
  Stories 故事成员三件对账；包
  形不符整份拒绝，不猜半份。
  .indd 专有二进制不认。
- **正文口径**：XMP 题名
  （META-INF/metadata.xml 的
  dc:title）先行；故事按跨页
  TextFrame 的 ParentStory 阅读
  序收（文件名序号不是页序，
  同一故事多框只收一次），未上
  版故事随后，块间空一行。段落
  运行按文档序直接拼接（运行常
  在词中切分，不补空格），Br
  是段内换行，表格格以制表符分
  隔、脚注/注释随段展开。同文
  段落是正文不去重。
- **不进正文**：只挂母版页的故
  事（页眉页脚组织文字，同
  Scribus 母版口径）、样式/字
  体/颜色定义、页面几何、链接
  图、XML/BackingStory 标记副
  本。没有故事正文（只有母版/
  只有样式）不认——读不出文
  字。
- **有界**：成员 XML 合计封顶
  64MiB、带 ENTITY 的成员拒绝
  （同办公文档口径）；故事
  4096、行数 10 万、字数 1600
  万、元素 40 万封顶，大文档只
  取前部。抽单个 .txt 进
  typetype-import-idml 缓存（同
  GIMP 缓存口径）。
- **全路同口径**：顶层拖放/粘贴/
  命令行/转发、文本对话框过滤
  器、文件夹内成员都认；命令行
  至多 20 个、坏包明说退出 2、
  usage 同步；压缩包内成员是嵌
  套容器不递归（同 .xcf 先
  例）。
- **不认的**：不写回 IDML 包，
  不跟随链接图与外链，不读
  .indd/.indt 专有二进制与
  InCopy .icml 故事包，不引入新
  依赖。

## 验证

新增守卫覆盖题名/跨页阅读序/
母版排除/未上版随后、运行拼
接/Br/软连字符/表格/脚注、大
写后缀、垃圾/错 mimetype/缺
designmap/错根不认、只有母版
与空故事不认、ENTITY 成员拒
绝、文件夹位置与坏文件跳过及
去重、包内不递归、行数封顶、
命令行接受/坏包/封顶/usage、
对话框过滤器与展开、桥接转
发；测试数据手写 IDML 包结构
（与真实文件同形，含母版/样
式/标记副本成员）。目标与相关
回归、ruff、ADR 索引/分层/动
态执行结果见提交信息。本阶段
无可见界面变化（过滤器后缀列
表除外），无截图。
