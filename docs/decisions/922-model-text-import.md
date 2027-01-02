# ADR-922: 3D 模型内嵌文字抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增模
> 型展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加模
> 型后缀。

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
PostScript/音频内嵌歌词/视频内嵌字幕与图
片内嵌文字，唯独 3D 模型文件本身全路不
认——本轮探针实证 .obj/.stl/.ply/.gltf/
.glb/.dae/.3mf/.amf/.x3d/.wrl/.vrml/
.step/.stp/.iges/.igs/.ifc/.3ds/.lwo/
.usda/.usdz 合法文件顶层分类均回 []。模
型的标题/说明/注释与对象·节点·材质名称
大量写在容器里，模型在手边却只能在建模软
件里逐条复制。各容器结构都是有界的（文本
行/JSON/XML/Part21 实体/块树/zip 成
员），stdlib 手写解析零依赖即可抽，不新增
依赖。只读本地文件、不联网（零服务器铁
律）；顶点/面片/坐标数据从不读入。

## 决策

- **新增模型展开单点**：MODEL_SUFFIXES
  二十后缀（.obj/.stl/.ply/.gltf/.glb/
  .dae/.3mf/.amf/.x3d/.wrl/.vrml/
  .step/.stp/.iges/.igs/.ifc/.3ds/
  .lwo/.usda/.usdz）走 _expand_model，
  文字抽成单个纯文本 .txt 落缓存
  typetype-import-model（7 天自清），
  kind 恒为 text 进同一分组封顶（20）与
  预览队列，下游零改动。
- **有界读法分两形**：文本形（OBJ/glTF/
  DAE/AMF/X3D/VRML/STEP/IGES/USDA）
  整读封顶 64MiB 同 DXF 口径；二进制形
  只 seek 走块结构（GLB 只读 JSON 块、
  3DS/LWO 走块树、二进制 STL 只读 80
  字节头、PLY 只读文件头），整文件大小不
  设限；3MF/USDZ 是 zip 容器，.model/
  .usda 成员合计封顶 64MiB。抽出文字
  1600 万字、条目 10 万、扫描 100 万封
  顶。顶点/面片/坐标/纹理数据一律按尺寸
  跳过不读入。
- **各容器口径**：OBJ（注释、o/g 名称、
  usemtl 材质名；mtllib 文件名与导出器自
  述注释不进）；STL（ASCII solid 名、二
  进制头打印文字）；PLY（头 comment/
  obj_info）；glTF/GLB（场景/节点/网
  格/材质/相机/骨骼/动画名称、asset 版
  权；generator 软件名与图片/访问器技术
  名不进）；COLLADA（asset 标题/主题/
  关键词/注释/作者、几何/材质/效果/相
  机/灯光/场景/节点/动画/控制器名称）；
  3MF（Title/Designer/Description/
  Copyright/LicenseTerms 元数据、对象
  与基础材质名称；Application 软件名不
  进）；AMF（文件/对象/材质/星座
  metadata 的 name/description/
  author/company；producer 不进）；
  X3D/VRML（meta/WorldInfo 标题与说
  明、Text 显示文字、MetadataString
  值；DEF 标识符不进）；STEP/IFC
  Part21（FILE_DESCRIPTION 说明、
  FILE_NAME 作者/机构、PRODUCT 与
  ORGANIZATION/PERSON 名称说明、IFC
  根实体 Name/Description、属性实体与
  IFCLABEL/IFCTEXT 值、\X2\ 等转义解
  码；文件名/时间戳/预处理软件不进）；
  IGES（Start 段散文、Global 产品标识/
  作者/机构、Directory 实体标签）；
  3DS（对象/材质/关键帧节点名称块树）；
  LWO（TAGS/SRFS 标签表、SURF 表面、
  LAYR 图层、VMAP 名称、DESC/TEXT/
  ANNO/AUTH 注释块）；USD（USDA 注
  释、prim 名称、doc/displayName；
  USDZ 内 .usda 成员同口径）。
- **正文口径**：标题作首行，其次说明/注
  释/对象·节点·材质名称，作者/机构/版权
  作尾行；多处同名合并去重。只有标题、没
  有名称/说明/注释时回空不冒充，坏文件/
  不存在同走空包承接。软件名、日期、文件
  名与坐标从不进正文。名称字节 UTF-8 优
  先、GBK 兜底（中文模型名常见 GBK）；
  XML 带 ENTITY 声明拒绝（防实体膨胀，
  同办公文档口径）。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明说退
  出 2、usage 同步；压缩包内模型同嵌套
  容器先例不递归。
- **不认的**：.fbx/.blend/.max/.skp/
  .dwg 等专有二进制（无 stdlib 解码）、
  .usdc 二进制 crate、.x3db 二进制
  X3D、纹理图片里的文字（不做 OCR）、
  骨骼权重/动画曲线等数值数据；不写标签
  回模型文件。

## 验证

新增守卫覆盖 OBJ 注释与名称、STL 双形、
PLY 头、glTF/GLB 名称与软件名排除、
COLLADA/3MF/AMF 元数据与名称、X3D/
VRML 说明与显示文字、STEP/IFC 实体与
转义、IGES 三段、3DS/LWO 块树、USDA/
USDZ、只有标题与坏文件回空、大写后缀、
文件夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展开、桥
接转发；目标与相关回归、ruff、ADR 索引/
分层/动态执行、全量分片与基线比对结果见
提交信息。本阶段无可见界面变化（过滤器后
缀列表除外），无截图。
