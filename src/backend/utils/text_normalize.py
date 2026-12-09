"""打字文本 Unicode 规范化单点（ADR-657）。

同一视觉文本有多种码点表示：``é`` 可为单码点 U+00E9（NFC），
也可为 ``e`` + 组合重音符 U+0301（NFD）；韩文音节同理可拆成
字母码点序列。macOS 侧文本（剪贴板、文件名、部分编辑器导出）
与跨平台贡献的 OTT 文本常带 NFD，而输入法上屏几乎恒为 NFC。
此前载文与输入都不做规范化：NFD 载文 + NFC 输入时视觉完全
相同的字被逐字判错、总字数对不上、完成判定永远不可达；
乱序还会把组合符与基字拆散到不同位置。

收敛到本叶子模块，任何层可导入：

- ``normalize_text``：统一 NFC。已是 NFC 时走 ``is_normalized``
  快路原样返回（中文文本恒 NFC，零拷贝、零行为变化）。
- 只做 NFC，不做 NFKC：NFKC 会把全角标点、①、²、罗马数字等
  兼容字符折成 ASCII/普通形式，改变打字目标本身——用户要练
  的正是原文字符，折叠等于偷换题目。
- 不剥离零宽字符/BOM：ZWJ 参与 emoji 组合、零宽空格可能是
  原文内容，是否保留是内容决策而非规范化决策，不在此处做。
"""

from __future__ import annotations

import unicodedata


def normalize_text(text: str) -> str:
    """返回 ``text`` 的 NFC 形式；已规范化时原样返回同一对象。"""
    if unicodedata.is_normalized("NFC", text):
        return text
    return unicodedata.normalize("NFC", text)
