# ADR-655: 打包资源根收口——resource_path 单点解析

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/packaging.py`、
> `config/app_paths.py`、`config/font_setup.py`、`config/container.py`、
> `integration/qt_local_text_loader.py`、
> `presentation/adapters/update_adapter.py`、`main.py`
> 前置：ADR-654 后续候选（app_paths 资源根与 qt_local_text_loader
> 仍按 `__file__`/`argv[0]` 上溯定位打包资源）

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
（ADR-648–654 修复在本地未推）；Copilot 评审无新增；voyager
SSH 仍 Connection closed，待推积压不变。本轮做 ADR-654 留下的
资源根候选，盘点发现资源定位散在六处各自猜：

1. **按 `__file__` 上溯仓库根**：`app_paths`（texts/ziti/
   trainer/fonts 播种、内置 ott-repo、高频字表）、`container`
   （内置 texts/fonts 目录）、`font_setup`（subset 字体）、
   `main.py`（QML 入口、RinUI import path、resourceBaseUrl）。
   Nuitka standalone 下编译模块的 `__file__` 指向 dist 内并不
   存在的镜像路径：Linux/Windows 上溯恰好落到 dist 根（数据
   就在 exe 旁），macOS `.app` 数据落 `Contents/Resources`
   时上溯到 `Contents/MacOS` 恒错——播种静默 0 个、内置
   ott-repo 离线 fallback 指向不存在目录、QML 主文件找不到。
   构建脚本对 updater 的三处落点探查（MacOS/Resources/
   Contents）已坐实 macOS 数据落点不固定。
2. **按 `sys.argv[0]` 父目录**：`qt_local_text_loader` 相对
   路径先拼 argv[0] 父目录。argv[0] 为裸命令名（PATH 启动）
   时 `Path(...).resolve()` 按当前目录拼出假路径；macOS
   Resources 落点同样恒错。
3. **自维护探查清单**：`update_adapter._updater_script_path`
   （ADR-654）自带 exe 目录 / 父目录 Resources / .app 三处
   探查，与其它资源定位口径分叉、易漂移。

## 决定

1. **资源根单点**：`utils/packaging.py` 新增
   `resource_path(*parts)` / `bundled_root_for(*parts)`。
   打包形态候选根：exe 目录、exe 父目录 `Resources`、exe
   父目录、`.app` 的 `Contents/Resources` / `Contents/MacOS`
   / 包根、argv[0] 父目录（仅 argv[0] 含路径分隔符时，裸
   命令名不按 cwd 拼）；开发形态为开发仓根 + argv[0] 父目录
   （保留旧 loader 的 bundle 候选行为）。compiled 形态不加
   开发仓根——真实 dist 里与 exe 目录重合，模拟时反而漏进
   真仓资源掩盖落点错误（全量首跑 5 则旧口径测试坐实）。
   按「候选根 + 相对路径存在」选根，都不存在回退首选候选
   （错误信息指向安装目录而非假路径）。
2. **六处调用方全改走单点**：app_paths 播种/内置仓/高频字、
   container 内置 texts/fonts、font_setup subset 字体、
   qt_local_text_loader 相对路径、update_adapter updater
   脚本、main.py QML 入口/RinUI import path/resourceBaseUrl
   （RinUI 与 QML 落不同根时两个 import path 都加）。
   `container._PROJECT_ROOT` 删除。

## 影响

- macOS `.app` 数据落 `Contents/Resources` 时播种、内置
  ott-repo、字体、QML、updater 首次全部定位正确；Linux/
  Windows dist 与开发形态行为不变（候选首项即原路径）。
- 新增 `tests/test_resource_root_closure.py` 8 则收口测试：
  开发根、dist 布局、macOS Resources 布局、裸 argv[0] 不落
  cwd、缺失回退 exe 目录、app_paths 播种+高频字、Qt loader
  相对路径、内置 ott-repo。`test_ota_archive_closure` 的
  updater 定位测试改 patch `packaging.is_compiled`。
- 无界面变化，不附截图。
- README 打包命令同步 workflow 包含项：补
  `resources/updater`（缺了 OTA updater 脚本不进包）、删
  不存在的 `config=config`（照抄命令 Nuitka 直接报错）。
- 后续候选：推送积压后看三平台 CI 新暴露面。
