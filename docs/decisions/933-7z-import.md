# ADR-933: 7z 包成员导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 7z 展开
> + cli_args/bridge 承接面。无新界面文字（R2）：
> 覆盖层角标/预览队列/对话框全部复用既有口径，
> 三对话框过滤器加 .7z 后缀。

## 盘点结论

导入线已认文件夹/压缩包/同容器包变体（ADR-928）/
单文件压缩/epub/办公文档与变体/网页·rtf/pdf/外挂
字幕/歌词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex 笔记
导出/XPS/Anki 卡组/旧版 Office/.msg/.webarchive/
Visio 绘图/draw.io·Excalidraw·SVG 图表/.dxf CAD
图纸/.kml·.kmz·.gpx 地理标注/播放列表/乐谱/本地
化翻译/PostScript/音频内嵌歌词/视频内嵌字幕/图片
内嵌文字/3D 模型内嵌文字/设计稿界面文字/白板文
字/数据库文字/结构化数据文字/平台条目文字/系统
安装包（ADR-929）/ISO 镜像（ADR-930）/Cabinet 包
（ADR-931）/XAR 包（ADR-932），唯主流归档 .7z 全
路不认。本轮探针实证 .7z 顶层分类回 []。字体包、
软件包里的 README/许可文本/字体只能先用系统工具
解包。手写有界头解析 + stdlib lzma/bz2/zlib 即可
展开，不新增依赖。只读本地文件、不联网（零服务
器铁律）。

## 决策

- **头定界**：7z 魔数守卫（普通文件/zip 改后缀不
  冒充，自解压前缀形不认），主版本号须 0；
  StartHeader 与 NextHeader 两处 CRC32 逐字对账，
  头（明文或编码头解出）封顶 64MiB，packed 段
  以文件总长定界。一切计数先与剩余字节对账再
  分配，防毒化头用巨计数骗内存。
- **编码头一层**：kEncodedHeader 的头本身是
  packed 流，解出后递归一层；ArchiveProperties/
  AdditionalStreamsInfo 只消费结构不取义。
- **folder 图解码**：coder 列表 + bind pair 连边
  + packed 入边按图走，不假设列表序就是解码序；
  只认单入单出线性链。Copy/LZMA/LZMA2/BZip2/
  Deflate 都是 stdlib 可解；BCJ/Delta/PPMD/AES/
  ZSTD 与复杂 coder（BCJ2 等）folder 跳过（同
  Cabinet 的 Quantum/LZX 口径），其余 folder 照
  常，加密包因此无可收成员。LZMA 字典按声明钳
  256MiB 防按声明分配 OOM，距离超钳后字典的
  folder 解码失败单独丢弃、不冒充。
- **solid 切片**：成员归属按 FilesInfo 大小与
  folder 解压总长逐字对账推导（SubStreamsInfo
  只作结构消费）；folder 顺序解压、只解到最远
  需求区间、只留需求切片（同 Cabinet 口径），
  扫描封顶同系统包 1GiB，解压超声明整 folder
  不认、不拿错位内容冒充。
- **成员口径同压缩包**：只收文本/字体/快照，代
  码/二进制不进、包内代码从不执行；路径逐段
  校验（.. /隐藏段/空段/绝对路径拒绝，反斜杠
  分隔同归一）、隐藏/系统/目录属性与 unix 模式
  链接/设备/FIFO 跳过、Anti 反条目跳过、空文
  件与零大小成员照收、同名后者覆盖、单成员与
  单包 64MiB 封顶。深度同压缩包 4 层。
- **承接面同口径**：顶层拖放/粘贴/命令行/转发、
  文本/字体/快照三对话框过滤器、文件夹内成员
  都认；命令行至多 20 个、坏包/无可收成员明说
  退出 2、usage 同步；包内包同嵌套容器先例不
  递归。
- **不认的**：BCJ/Delta/PPMD/AES/ZSTD folder 与
  复杂 coder（无 stdlib 解码，不引入新依赖）；
  external 名字/folder 定义（存 packed 流里）；
  多卷分卷（.7z.001）与自解压前缀形；.msi/
  .dmg/.snap 专有容器（ADR-929/930/931 口径不
  变）；不写文字回原包、不逐成员验 CRC（头 CRC
  与解码长度对账作守卫，同 zip 口径）。

## 验证

新增守卫覆盖 solid 成员分组/中文名/内容逐字、
五种 coder 与大写后缀、非 solid 与子流/digest
变体、编码头、coder 链图序、未知/加密 folder
跳过而其余照常、solid 大成员前后切片偏移、坏
包/zip 冒充/截断/头 CRC 损坏/无可收成员不冒充、
越界/绝对/隐藏/深层/链接属性/隐藏属性/反条目
拒绝而其余照常与反斜杠名归一、同名后者覆盖与
零大小成员、文件夹位置与去重、包内包不递归、
不认清单保持不认、命令行接受/坏包/封顶/usage、
对话框过滤器与展开、桥接转发；目标与相关回归、
ruff、ADR 索引/分层/动态执行、全量分片与基线
比对结果见提交信息。本阶段无可见界面变化（过
滤器后缀列表除外），无截图。
