# ADR-848: .ttc 集合字体导入（对话框/拖放/仓储同口径）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，字体仓储、播种、桥接对话框与拖放槽、拖放区。

## 盘点结论

中文系统字体大量以 .ttc（TrueType Collection）分发
（Windows 微软雅黑 msyh.ttc、宋体 simsun.ttc，Noto Sans
CJK 亦为 .ttc），但五处入口全只认 .ttf/.otf：仓储扩展名
集、种子复制、字体对话框过滤器、桥接拖放后缀集、拖放区
正则。矛盾在于仓储魔数白名单自 ADR-676 起就含 `ttcf`
——把 .ttc 改名 .ttf 就能导入并正常加载，拒的只是扩展名。
离屏实测 Qt `addApplicationFont` 对 NotoSansCJK-Regular.ttc
返回有效 id 与全部 family，FontLoader 同路可载。

## 决策

- **五处同口径扩认 .ttc**：`FileFontRepository._FONT_EXTENSIONS`、
  `ensure_user_fonts_seeded` 种子集、对话框过滤器
  `字体文件 (*.ttf *.otf *.ttc)`、桥接 `loadDroppedFontFiles`
  后缀集、UploadDropArea 字体正则 `(ttf|otf|ttc)`。不留
  「拖得进选不进 / 选得进列不出」的口径差；kind 仍为
  font，图标/批量/角标/汇总回报全不变，无提示文字（R2）。
- **一文件一条目**：身份键仍是主干名（ADR-686/695），
  A.ttc 与 A.ttf 同主干仍互斥、删除一并清。集合内多个
  face 不拆条目，FontLoader 取首个 family——与此前改名
  .ttf 导入的行为逐字一致；多 face 选择需新 UI 与新身份
  口径，不在本轮。
- **不扩 .woff/.woff2**：网页字体格式，Qt FontLoader
  不保证可载，且魔数白名单不含 wOFF/wOF2；扩了会重演
  ADR-676 的假成功。不扩无扩展名。

## 验证

- `tests/test_adr848_ttc_font_import.py`：仓储认 .ttc
  （ttcf 魔数入库/列出/同主干互斥/删除）、假 .ttc 仍被
  魔数拒、桥接拖放认 .ttc/.TTC 且 .woff2 仍拒、五处
  口径一致断言；ADR-843 旧断言同步。
- 离屏探针（合成拖放 + FontLoader 载真 .ttc）与全量
  分片结果见提交信息。
