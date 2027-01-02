# ADR-740: 文件系统语义 + 默认编码预检——macOS/Windows 专属失败面收口

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739）。PR #55 远端
> head `8d1a345` 未变、voyager 不在线，ADR-726–739
> 修复全在本地待推。本轮补 ADR-739 未覆盖的两面：
> 文件系统语义（大小写不敏感、Windows 保留名）与
> 平台默认编码（Windows 代码页 / C locale ASCII）。

## 背景（逐面实测）

- 文件名面：`git ls-files` 2197 个被跟踪路径逐项核——
  大小写不敏感碰撞 0、Windows 保留设备名
  （CON/PRN/AUX/NUL/COM1-9/LPT1-9）0、非法字符/
  尾随点空格 0。当前干净，但此前无门禁：Linux 上
  新增一个仅大小写不同的文件，macOS APFS / Windows
  NTFS 检出即互相覆盖，本地全绿测不出。
- 编码面：AST 扫 src/tests/scripts/tools/main.py——
  裸 `read_text()`/`write_text()`/文本 `open()` 无
  `encoding=` 者 0（归档 tarfile `w:gz` 等二进制面
  除外）；产品代码 `subprocess text=True` 无
  `encoding=` 者 0。前几轮收口已把口径做对，但同样
  无门禁防回潮：Windows CI 默认编码是区域代码页、
  C locale 是 ASCII，一处裸读中文文本即
  `UnicodeDecodeError` 或静默乱码。
- 实证：`LC_ALL=C PYTHONCOERCECLOCALE=0
  PYTHONUTF8=0`（默认编码与文件系统编码均 ASCII）
  下单进程全量 14729 passed / 42 failed / 3 errors，
  42 红逐项归因全部是中文文件名在 ASCII 文件系统
  编码下 `UnicodeEncodeError`（pathlib/tempfile
  编码路径），无一例是文本内容默认编码问题——
  编码面口径实证干净。ASCII 文件系统编码不是
  CI 危害：Windows/macOS 文件系统编码均为 UTF-8，
  Linux C locale 默认被 PEP 538 强制为 C.UTF-8，
  只有用户同时关掉强制与 UTF-8 模式才落到 ASCII；
  该极端环境下中文文件名本就不可用，不为它改
  产品（与 ADR-739 静态危害的判定口径一致：
  只修真平台会踩的面）。

## 决策

- 三则门禁进 `tests/test_ci_platform_closure.py`
  （9 → 12 则）：
  1. 被跟踪文件名：大小写不敏感碰撞、Windows
     保留名/非法字符/尾随点空格/控制字符一律红；
     `git ls-files -z` 为空也红（没验收到不许绿灯，
     续 ADR-728–731 口径）。
  2. 文本 IO 显式编码：AST 扫四根目录 + main.py，
     `read_text`/`write_text`/文本 `open` 须带
     `encoding=`；二进制/归档模式与
     `opener.open(url)` 非文件面除外，零参
     `.open()`（Path 裸文本读）仍在此列。
  3. 产品/脚本代码 `text=True`/
     `universal_newlines=True` 须带 `encoding=`；
     测试侧假 kwargs 捕获不在此列。
- 产品代码零改动，无界面变化。

## 影响

- 任一面回潮本地即红，不等远端三平台。CI 转绿仍
  须 voyager 在线推送后远端重跑确证；三仓积压
  待推不变（typetype 本轮提交、texts `4d58bff`、
  hub `e6e7c38`）；hub verify 无签名维持治理例外。
