# ADR-940: XDXF 词典 .xdxf/.xdxf.dz 导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand XDXF
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .xdxf/.xdxf.dz 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字幕/邮
件/数据库/结构化/平台条目/安装包/ISO/
Cabinet/XAR/7z/ar·cpio/.Z·LZMA/MDict
词典 .mdx（ADR-936）/StarDict 词典
.ifo（ADR-937）/DSL 词典 .dsl
（ADR-938）/dictd 词典 .index
（ADR-939）等，唯 XDXF 电子词典全路
不认——XML 词典交换格式、GoldenDict
同样以此分发词典，词条与释义正是跟打
素材，却只能在词典软件里逐条复制。本
轮探针实证 .xdxf/.xdxf.dz 顶层与文件
夹分类均回 []。格式是单个 XML 文件
（lexicon 装 ar 词条、k 词头、def 释
义，visual/logical 两形），.xdxf.dz
是其 dictzip 压缩形，stdlib
ElementTree 有界解析即可展开，不新增
依赖。只读本地文件、不联网（零服务器
铁律）。

## 决策

- **认的形**：.xdxf 单文件与 .xdxf.dz
  dictzip 压缩形（后缀大小写两形，判
  定一律 name.lower().endswith）。
  根元素不是 xdxf 整份拒绝；带 ENTITY
  声明拒绝防实体膨胀（同大纲口径）；
  编码声明 expat 不认识（如 GBK）时回
  落网页解码单点（同大纲口径）。
  lexicon 包裹的 ar 与直接挂在根下的
  ar 都认（后者是部分生产者的写法）。
- **正文口径**：full_name 作卷首行，
  description 与 abbreviations 缩略
  语全称表是元数据不进正文。词条序保
  真不去重（同电子书章节口径），多 k
  同义词词头共用释义、词头行在前；
  visual 形释义直接装在 def 里（br 分
  行、ex 例句独行），logical 形 def
  里装 dtrn 译文/ex 例句
  （ex_orig/ex_transl 分行）/sr 参见
  等结构行；tr 音标/gr 语法/kref·iref
  参见/co 注释/abb 缩略/opt 可选部分
  等行内标记剥掉留文字，iref 的 href
  不进正文。只有词头没有释义（或只有
  元数据）不冒充，整份回空（同
  MDict/StarDict/DSL/dictd）；空释义
  与无词头词条跳过不拖垮整份。
- **有界**：entered 同步判定只取封顶
  前部词条；词条 10 万、行 10 万、字
  数 1600 万、扫描/解压 64MiB 全封顶
  （同 dictd/DSL 口径）。XML 整份解
  析，超封顶整份拒绝不猜（同大纲口
  径，截断的 XML 无从解析）；缓存
  typetype-import-xdxf 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .xdxf 是嵌套容器不递归（同 .ifo 先
  例，不进包内成员口径）。
- **不认的**：Babylon .bgl、ZIM 离线
  维基（现行文件多 zstd 簇、stdlib 无
  解码器）、Slob 等专有/无 stdlib 解码
  的词典容器不认，不引入新依赖；不写
  文字回词典文件。

## 验证

新增守卫覆盖 visual/logical 两形/卷
首/多词头/重复词头、dictzip 与 GBK
编码声明与大写后缀、根不对/坏 XML/
ENTITY 声明不认、只有词头/只有元数
据/空文件/坏 dictzip 不认、空释义与
无词头跳过及无 lexicon 包裹、文件夹
位置与坏文件跳过及去重、包内不递
归、行数封顶保前部、命令行接受/坏文
件/封顶/usage、对话框过滤器与展开、
桥接转发；测试数据手写 XDXF。目标与
相关回归、ruff、ADR 索引/分层/动态
执行结果见提交信息。本阶段无可见界面
变化（过滤器后缀列表除外），无截图。
