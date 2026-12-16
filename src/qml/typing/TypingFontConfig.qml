// TypingFontConfig.qml — 跟打页字体配置（Phase 4-part4）
// 从 TypingPage.qml 抽出：内置默认字体 + 用户自选字体两个 FontLoader
// 与共享 FontMetrics 整体迁入，行为逐字保留。
// 组件不直接碰 appBridge：用户字体路径由调用方以 readerFontPath
// 传入（原地保留 Windows 路径转 file:/// 的处理）；resourceBaseUrl
// 为应用级上下文属性，与 ToolLine 等组件的用法一致。
// 缩放状态仍属本组件：sharedFontSize 可写，调用方（TypingShortcuts
// 的缩放信号接线处）做 Math.min/max 钳制，上限 72 / 下限 8 / 步进 2。
import QtQuick 2.15

Item {
    id: root

    // 调用方传入：appBridge ? appBridge.readerFontPath : ""
    property string readerFontPath: ""
    // 阅读/跟打共享字号（初始 40，与原 FontMetrics.sharedFontSize 一致）
    property int sharedFontSize: 40
    // 解析后的字体族：用户字体就绪优先，次选内置字体，均未就绪回退
    // 系统等宽族（ADR-786：通用名 monospace 在 macOS/Windows
    // 触发 Qt 字体别名警告；上下文属性缺席的独立预览回退通用名）
    readonly property string fontFamily: {
        if (userFontLoader.status === FontLoader.Ready)
            return userFontLoader.name;
        if (defaultFontLoader.status === FontLoader.Ready)
            return defaultFontLoader.name;
        return typeof systemFixedFontFamily !== "undefined" ? systemFixedFontFamily : "monospace";
    }
    // 当前字号下的行高（原 fontMetricsText.height 的调用方等价物）
    readonly property real lineHeight: fontMetrics.height

    // 内置默认字体（fallback）
    FontLoader {
        id: defaultFontLoader
        source: resourceBaseUrl + "fonts/LXGWWenKai-Regular-subset.ttf"
    }

    // 用户自选字体：初始用属性绑定加载，后续用信号更新
    FontLoader {
        id: userFontLoader
        source: {
            if (!root.readerFontPath)
                return "";
            // Windows 路径（D:\\...）直接拼 "file://" 会被解析成非法 URL，统一转 file:/// 形式；
            // 路径段逐段百分号编码（ADR-743）：未编码的 # 被当片段截断、
            // %XX 被解码成别的字符、? 被当查询截断，字体静默加载失败
            var p = root.readerFontPath.replace(/\\/g, "/");
            var prefix = p.indexOf("//") === 0 ? "file:" : (p.charAt(0) === "/" ? "file://" : "file:///");
            var encoded = p.split("/").map(function (seg, i) {
                // Windows 盘符段 "D:" 的冒号是 URL 结构，不能编码
                if (i === 0 && /^[A-Za-z]:$/.test(seg))
                    return seg;
                return encodeURIComponent(seg);
            }).join("/");
            return prefix + encoded;
        }
    }

    // 阅读区字体配置
    FontMetrics {
        id: fontMetrics
        font.family: root.fontFamily
        font.pointSize: root.sharedFontSize
    }
}
