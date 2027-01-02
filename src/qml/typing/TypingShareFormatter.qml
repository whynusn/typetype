// TypingShareFormatter.qml — 跟打页发文格式构建子系统（Phase 4-part5）
// 从 TypingPage.qml 的 ToolLine.onRequestSendText 抽出：发文格式组装
// 逻辑整体迁入，行为逐字保留。
// 组件为纯函数组件：不直接碰 appBridge / upperPane，全部输入由调用方
// 以参数传入（标题、正文、分片/晴发文状态、段号信息），返回组装好的
// 发文字符串，调用方只负责复制到剪贴板与成功通知。
// 组装格式参考 TypeSunny 的 sender_content：标题行 + 正文 + 段尾行。
import QtQuick 2.15
import "../helpers/CodePointText.js" as CodePointText

Item {
    id: root

    // 构建发文格式字符串。参数与原内联实现的一一对应：
    // title 取 appBridge.textTitle（空时回退“未命名文本”）；
    // sliceMode / isWenlaiActive / sliceIndex / totalSliceCount /
    // wenlaiSegmentLabel / textId 均取 appBridge 对应属性。
    function buildSendText(title, text, sliceMode, isWenlaiActive, sliceIndex, totalSliceCount, wenlaiSegmentLabel, textId) {
        // ADR-725：title/text/label 只认 string，bool 只认真 bool；
        // 段号整串校验（parseInt 部分解析不造假段号），
        // sliceIndex 钳 [1, total]，计数有限才接受。
        title = typeof title === "string" ? title : "";
        text = typeof text === "string" ? text : "";
        sliceMode = sliceMode === true;
        isWenlaiActive = isWenlaiActive === true;
        totalSliceCount = (typeof totalSliceCount === "number"
                && isFinite(totalSliceCount))
            ? Math.max(0, Math.min(1000000, Math.floor(totalSliceCount))) : 0;
        sliceIndex = (typeof sliceIndex === "number"
                && isFinite(sliceIndex)) ? Math.floor(sliceIndex) : 1;
        if (totalSliceCount > 0)
            sliceIndex = Math.max(1, Math.min(totalSliceCount, sliceIndex));
        wenlaiSegmentLabel = (typeof wenlaiSegmentLabel === "string"
                && /^\d+\/\d+$/.test(wenlaiSegmentLabel))
            ? wenlaiSegmentLabel : "";
        textId = (typeof textId === "number" && isFinite(textId)
                && textId > 0)
            ? Math.min(1000000000, Math.floor(textId)) : 0;
        // ponytail: 分片模式下标题末尾有 " X/Y" 后缀（载文 1/50），
        // 方括号里已有 [段 X/Y]，去掉标题中的避免重复
        var displayTitle = title || qsTr("未命名文本");
        if (sliceMode || isWenlaiActive) {
            displayTitle = displayTitle.replace(/ \d+\/\d+(?:（乱序）)?$/, '');
        }
        // ADR-690：字数按码点（后端 len 口径），星平面字不算两个。
        var charCount = CodePointText.codePointCount(text);
        var metaParts = [];

        // 段号信息：分片模式取实际段号，否则默认 1/1（QQ 机器人解析需要）
        // 确定段号：分片→sliceIndex，晴发文→wenlaiSegmentLabel，有 textId→用它，否则 1
        var seg = 1;
        var segTotal = 0;
        if (sliceMode && totalSliceCount > 0) {
            seg = sliceIndex;
            segTotal = totalSliceCount;
        } else if (isWenlaiActive && wenlaiSegmentLabel) {
            var wenlaiParts = wenlaiSegmentLabel.split("/");
            seg = parseInt(wenlaiParts[0]) || 1;
            segTotal = parseInt(wenlaiParts[1]) || 0;
        } else if (textId && textId > 0) {
            seg = textId;
        }
        // ADR-725：段号钳 [1, total]，巨数/NaN 不进发文格式。
        if (segTotal > 1000000) segTotal = 1000000;
        if (segTotal > 0) seg = Math.max(1, Math.min(segTotal, seg));
        else if (!(seg > 0) || !isFinite(seg)) seg = 1;
        // 段号信息
        if (segTotal > 0) {
            metaParts.push(qsTr("段 %1/%2").arg(seg).arg(segTotal));
        } else {
            metaParts.push(qsTr("段 %1").arg(seg));
        }
        metaParts.push(qsTr("%1字").arg(charCount));

        var firstLine = displayTitle + " [" + metaParts.join(" ") + "]";
        var footer = "-----第" + seg + "段-TypeType";
        return firstLine + "\n" + text + "\n" + footer;
    }
}
