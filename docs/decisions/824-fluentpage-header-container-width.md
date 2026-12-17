# ADR-824: FluentPage 头部容器宽出视口 51px 根因修复

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-818/819/820 探针历轮残差
> 「FluentPage 容器宽出视口 51px」。本轮定位并收口。

## 盘点结论（实证）

真实 app 离屏探针（五页 × 窗宽 560/800/1024 ×
文字倍率 100/125/150/200%）：宽出的不是内容列，
是 FluentPage 内 Flickable 里的 headerContainer
（contentHeader 插槽的 Row）。它此前
`width: fluentPage.width` 取整页宽，但 Flickable
本身已被 Page 的 leftPadding 偏移（默认 56，
个人中心/载文页自设 20），页右缘距窗右 5px，
于是右缘宽出窗口 padding−5px：设置/薄弱字/上传
三页恒 51px，个人中心/载文恒 15px，与窗宽和
文字倍率无关（padding 不随倍率缩放）。

当前无可见影响：没有任何页面使用 contentHeader，
Row 高 0，Flickable 带 clip，contentWidth 为 -1
无横向滚动。但这是潜伏的真几何错误而非探针
假阳性：一旦往 contentHeader 放内容，右段会被
裁掉且无横向滚动可达，键盘焦点同样够不着。
（同轮探针里 EmptyState「宽出」则是 boundingRect
口径假阳性——其原点与宽度都在窗内；趋势指标/
载文来源切换器的宽出是设计内横向 Flickable，
导航背景矩形宽出 7px 是背景出血，均不在本轮。）

## 决策

- **headerContainer 与内容列同 x 同宽**
  （`x: container.x; width: container.width`，
  RinUI 本地修改 35）：头部与正文左右缘对齐，
  wrapperWidth 封顶居中时同理。一处修复惠及五页，
  不逐页打补丁。
- 内容列、页眉、padding 全部不动，100%×1024×700
  常规几何不变；文字一字不删（R2），加载/空/错
  三态与键盘可达性不受影响（空 Row 无焦点项）。

## 验证

- 目标测试 tests/test_adr824_fluentpage_header_width.py
  + ruff check/format 过。
- 探针改后五页 × 560/800/1024：headerContainer
  右缘与内容列右缘齐平（默认档 1024 窗 963、
  800 窗 739、560 窗 499），51/15px 宽出归零；
  截图 hidden_files/screenshots/adr824/（含
  adr824-before/ 改前对照，界面无可见变化）。
- 全量分片与空基线比对见提交信息。
- 残差：导航背景矩形宽出 7px（背景出血，窗内
  无内容被裁）；设计内横向滚动区（趋势指标、
  载文来源切换）维持 ADR-816/820 口径。
