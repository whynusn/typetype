# ADR-957: Krita 文档 .kra/.krz 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Krita 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加两个后缀。

## 盘点结论

导入线版式/绘图侧已认 Scribus
（ADR-956）、Visio、draw.io/
Excalidraw/SVG 图表与 Sketch/XD
设计稿，唯 Krita 绘画文档全路不
认——.kra（.krz 是同容器不带合并
预览的形）是开源绘画软件 Krita
的原生格式，海报/漫画的文字形状
正文只能在 Krita 里逐层复制。本
轮探针实证 .kra 顶层分类回 []。
格式是 zip 容器：maindoc.xml 载
画布与图层树、documentinfo.xml
载题名与摘要，文字形状在形状/矢
量图层目录的 content.svg 里，
zip+XML 标准库解析抽取即可展开，
不新增依赖。只读本地文件、不联
网（零服务器铁律）。

## 决策

- **认的形**：.kra/.krz 两个后缀（大
  小写两形，判定一律 name.lower()-
  .endswith），包内须有 maindoc.xml
  且根为 DOC、直属 IMAGE 子元素，
  后缀与内容形不符整份拒绝。
- **正文口径**：documentinfo.xml 的
  about/title 题名先行（缺时回落
  IMAGE name，与正文首行同名不重
  复），abstract/description 摘要
  随后（同文去重）；形状/矢量图层
  content.svg 按成员自然序（layer2
  在 layer10 前）、块间空一行，SVG
  text 元素按文档序、tspan 定位分
  行（同 SVG 图表口径 ADR-912）。
- **不进正文**：图层名是组织标记不
  进，像素数据与 mergedimage 合并
  预览是图像不进，defs/script/
  style/metadata 与隐藏子树整棵跳
  过，subject/keyword/作者/日期等
  元数据不进。没有文字形状（只有
  题名/只有图层）不认——纯绘画文
  档读不出文字。
- **坏成员**：成员 XML 合计封顶
  64MiB、带 ENTITY 声明的成员拒
  绝防实体膨胀（同办公文档口径）；
  单个坏 content.svg 跳过不拖垮整
  份，maindoc.xml 本身坏则整份拒
  绝。
- **有界**：entered 同步判定只取封顶
  前部；SVG 成员 2000、元素 40
  万、行数 10 万、字数 1600 万封
  顶，大画布只取前部。抽单个 .txt
  进 typetype-import-krita 缓存
  （同 Scribus 缓存口径）。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件
  夹内成员都认；命令行至多 20
  个、坏文件明说退出 2、usage 同
  步；压缩包内成员是嵌套容器不递
  归（同 .sla 先例）。
- **不认的**：不写回 Krita 文件，不
  跟随图片/链接外链，不读同目录伴
  随文件，不做 OCR 识别像素里的
  字，不引入新依赖。

## 验证

新增守卫覆盖题名/摘要与多图层顺
序、IMAGE name 回落、题名同名不
重复、大写后缀、垃圾/无
maindoc/错根/无 IMAGE 不认、没
有文字形状不认、ENTITY 成员跳过
不拖垮整份、文件夹位置与坏文件
跳过及去重、包内不递归、行数封
顶、命令行接受/坏文件/封顶/
usage、对话框过滤器与展开、桥接
转发；测试数据手写 Krita 文档
（与真实文件同形，含合并预览与
像素成员）。目标与相关回归、
ruff、ADR 索引/分层/动态执行结
果见提交信息。本阶段无可见界面
变化（过滤器后缀列表除外），无
截图。
