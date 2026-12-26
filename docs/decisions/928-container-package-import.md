# ADR-928: 容器包变体成员导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 压缩包后
> 缀表 + cli_args/bridge 承接面。无新界面文字
> （R2）：覆盖层角标/预览队列/对话框全部复用
> 既有口径，三对话框过滤器加包变体后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/外挂字幕/歌
词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/
MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧
版 Office/.msg/.webarchive/Visio 绘图/
draw.io·Excalidraw·SVG 图表/.dxf CAD 图
纸/.kml·.kmz·.gpx 地理标注/.m3u·.m3u8·
.pls·.cue·.xspf·.asx 播放列表/.musicxml·
.mxl·.mscz·.mscx 乐谱/.resx·.strings·
.arb·.ftl·.mo 本地化翻译/.ps·.eps·.epsf
PostScript/音频内嵌歌词/视频内嵌字幕/图
片内嵌文字/3D 模型内嵌文字/设计稿界面
文字/白板文字/数据库文字/结构化数据文
字/平台条目文字，唯压缩包只认 .zip 与 tar
家族后缀——同是 zip/tar 容器的包变体全路不
认。本轮探针实证 .jar/.war/.ear/.aar/.apk/
.ipa/.whl/.egg/.nupkg/.vsix/.xpi/.crx/
.oxt/.appx/.msix/.alfredworkflow/.zipx 与
.box/.crate 合法包（内含 readme.txt）顶层
分类均回 []。这些包里常有 README/许可文本/
字体/快照，文字在包里却只能先改后缀或解
压。stdlib zipfile/tarfile 零依赖即可展开，
不新增依赖。只读本地文件、不联网（零服
务器铁律）。

## 决策

- **后缀表扩入同容器变体**：ZIP_SUFFIXES
  扩 .zipx/.jar/.war/.ear/.aar/.apk/.ipa/
  .whl/.egg/.nupkg/.vsix/.xpi/.crx/.oxt/
  .appx/.msix/.alfredworkflow，TAR_SUFFIXES
  扩 .box/.crate；展开单点、缓存、封顶全
  部复用 ADR-865/866 口径，下游零改动。
- **成员口径不变**：只收文本/字体/快照成
  员，代码/二进制/清单 XML 不进；成员路
  径逐段校验、隐藏/符号链接/加密成员跳
  过、单成员与单包 64MiB 封顶、扫描预算
  共用；嵌套包不递归，从不执行包内代码
  （.apk/.jar 等只当容器读）。
- **.crx 前缀头**：Chrome 扩展包的 Cr24
  头在 zip 数据之前，zipfile 按自解压拼接
  形读（探针实证），不写专用解析。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本/字体/快照三对话框过滤
  器、文件夹内成员都认；命令行至多 20
  个、坏包/无可收成员明说退出 2、usage
  同步；包内包同嵌套容器先例不递归。
- **不认的**：成员确无可收类的包——.gem/
  .unitypackage/.appxbundle/.msixbundle
  是嵌套包（内层包不递归，认了只回空
  包）、.cbz/.cbt 纯图片漫画、.snupkg 纯
  符号、.ova 纯磁盘镜像、.odb 成员多为
  XML/脚本；.7z/.rar/.tar.zst 无 stdlib
  解码维持不认；不写文字回原包。

## 验证

新增守卫覆盖 zip 变体逐后缀展开且只收成
员、tar 变体两形、字体/快照成员分组、
.crx 前缀头、大写后缀、坏包与无可收成员
不冒充、不认清单保持不认、成员路径越界
拒绝、文件夹位置与去重、包内包不递归、
命令行接受/坏包/封顶/usage、对话框过滤
器与展开、桥接转发；目标与相关回归、
ruff、ADR 索引/分层/动态执行、全量分片
与基线比对结果见提交信息。本阶段无可见
界面变化（过滤器后缀列表除外），无截图。
