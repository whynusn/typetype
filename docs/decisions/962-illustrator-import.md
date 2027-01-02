# ADR-962: Illustrator 文档 .ai/.ait 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> Illustrator 头分发 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加两个后缀。

## 盘点结论

导入线绘图侧已认 Krita（ADR-957）、
GIMP（ADR-960）、Scribus（ADR-956）、
KiCad（ADR-958）、FreeCAD（ADR-959）
与 InDesign IDML（ADR-961），唯 Adobe
Illustrator 原生文档 .ai 与其模板
.ait 全路不认——海报/画册的画板文字
只能在 Illustrator 里逐框复制。本轮
探针实证 .ai/.ait 顶层分类回 []。
ADR-923 曾把 .ai 与 .fig/.indd 一并
列为专有二进制不认，复核格式事实后
推翻该半句：.ai 实为双形容器。现代
形是 PDF 兼容包（%PDF- 头、画板即
PDF 页、私有编辑数据在 PieceInfo 的
AIPrivateData 流里），旧版（3–8）形
是 PostScript（%!PS 头、文本算子
Tx/TX，Adobe Illustrator File Format
Specification 7.0 §15）。两形正文都
已有展开单点（PDF ADR-873、
PostScript ADR-918），缺的只是按头
分发与私有数据隔离，不新增依赖。
只读本地文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.ai/.ait 后缀（大小写
  两形，判定一律 name.lower()-
  .endswith），只看文件头分发：%PDF-
  头走 PDF 展开单点逐画板（页）抽文
  字层，%!PS 头或 DOS EPS 二进制预
  览头走 PostScript 展开单点抽
  show 家族与 Illustrator 文本算子
  Tx/TX。头形不符整份拒绝，不按后
  缀猜容器。
- **私有数据不进正文**：PDF 形只抽
  页面文字层，PieceInfo 私有编辑数
  据流从不读；PostScript 形剥
  %%BeginPrivate 私有段与
  %AI*_PrivateDataBegin/End 私有编
  辑数据段，%%EOF 之后（Illustrator
  EPS 私有副本所在处）整段不扫——私
  有副本与页面正文同文，扫了必重复
  （%%BeginDocument 内嵌文档的
  %%EOF 不截断外层）。该隔离在
  PostScript 单点生效，Illustrator
  存的 .eps 同口径受益。
- **路径文字不断碎**：旧版形路径文
  字逐字 Tm 定位，逐字 show 攒成的
  缓冲不因 Tm 断行（竖排逐字同口
  径），整词 show 后的 Tm 照常断行。
- **读不出即不认**：未勾 PDF 兼容
  （页上无文字层、私有数据才是本
  体）、文字已转曲、加密、损坏、旧
  版形只有题名没有 show，一律回空
  走既有空包承接面，题名不冒充正文。
- **有界**：缓存/封顶与 PDF/
  PostScript 两单点同口径（64MiB、
  页数/行数/字数封顶），抽单个 .txt
  进同一缓存。绝不执行 PostScript，
  不解析私有编辑数据。
- **全路同口径**：顶层拖放/粘贴/命
  令行/转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、
  坏文件明说退出 2、usage 同步；压
  缩包内成员是嵌套容器不递归（同
  .idml 先例）。
- **不认的**：不写回 .ai，不读私有
  编辑数据里的图层/对象名，不做
  OCR 救转曲文字，.fig/.indd 专有
  二进制仍不认，不引入新依赖。

## 验证

新增守卫覆盖 PDF 形画板序与私有流
排除、.ait 模板与大写后缀、旧版形
Tx/TX 与私有段/%%EOF 后私有副本排
除（含 .eps 同口径）、路径文字逐字
Tm 合并与整词断行、DOS EPS 预览头
形、垃圾/zip/错头/空文件不认、转曲
无文字层与只有题名不认、文件夹位
置与坏文件跳过及去重、包内不递
归、命令行接受（双形）/坏文件/封
顶/usage、对话框过滤器与展开、桥
接转发；测试数据手写双形结构（与
真实文件同形，含私有流/私有段成
员）。目标与相关回归、ruff、ADR 索
引/分层/动态执行结果见提交信息。本
阶段无可见界面变化（过滤器后缀列
表除外），无截图。
