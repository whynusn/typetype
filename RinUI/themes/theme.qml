pragma Singleton
import QtQuick 2.15

Item {
    id: themeManager

    property var currentTheme: null
    readonly property var mode: ({
        Light: "Light",
        Dark: "Dark",
        Auto: "Auto"
    })
    readonly property var light: Qt.createQmlObject("import '../themes'; Light {}", themeManager)
    readonly property var dark: Qt.createQmlObject("import '../themes'; Dark {}", themeManager)

    readonly property var effect: ({
        Mica: "mica",
        Acrylic: "acrylic",
        Tabbed: "tabbed",
        None: "none"
    })

    // 初始化时设置默认主题
    Component.onCompleted: {
        if (!_isThemeMgrInitialized()) {
            currentTheme = Qt.createQmlObject("import '../themes'; Light {}", themeManager)
        } else {
            Utils.primaryColor = getThemeColor()
            // ADR-803：启动即把持久化的减少动态效果同步进 Utils，
            // 此前 reducedMotion 从未被赋值、恒为 false。
            Utils.reducedMotion = ThemeManager.get_reduced_motion()
            // ADR-815：启动即同步持久化的界面文字大小。
            Utils.textScale = ThemeManager.get_text_scale()
            setTheme(ThemeManager.get_theme_name())
        }
    }

    function _isThemeMgrInitialized() {
        // 退出期 context property 先被清成 null（不是 undefined），
        // 只判 undefined 会让绑定在析构期对 null 调方法刷 TypeError（ADR-653）
        return typeof ThemeManager !== "undefined" && ThemeManager !== null
    }

    function isDark() {
        return currentTheme.isDark
    }

    function setBackdropEffect(effect) {
        if (!_isThemeMgrInitialized()) {
            console.error("ThemeManager is not defined.")
            return -1
        }
        return ThemeManager.apply_backdrop_effect(effect)
    }

    // ADR-803：减少动态效果读写（持久化在 ThemeManager，
    // 生效面是 Utils.reducedMotion + animationDuration 路由）。
    function getReducedMotion() {
        if (!_isThemeMgrInitialized())
            return Utils.reducedMotion
        return ThemeManager.get_reduced_motion()
    }

    function setReducedMotion(enabled) {
        if (!_isThemeMgrInitialized()) {
            Utils.reducedMotion = enabled === true
            return
        }
        // 落盘成功后经 reducedMotionChanged 同步 Utils；
        // 等值时 ThemeManager 不发信号，Utils 本就一致。
        ThemeManager.set_reduced_motion(enabled === true)
    }

    // ADR-815：界面文字大小读写（持久化在 ThemeManager，
    // 生效面是 Utils.textScale + typography 字阶绑定）。
    function getTextScale() {
        if (!_isThemeMgrInitialized())
            return Utils.textScale
        return ThemeManager.get_text_scale()
    }

    function setTextScale(scale) {
        if (!_isThemeMgrInitialized()) {
            var steps = [1.0, 1.25, 1.5, 2.0]
            var best = steps[0]
            for (var i = 0; i < steps.length; i++)
                if (Math.abs(steps[i] - scale) < Math.abs(best - scale))
                    best = steps[i]
            Utils.textScale = best
            return
        }
        // 落盘成功后经 textScaleChanged 同步 Utils；
        // 等值时 ThemeManager 不发信号，Utils 本就一致。
        ThemeManager.set_text_scale(scale)
    }

    function getBackdropEffect() {
        if (!_isThemeMgrInitialized()) {
            console.error("ThemeManager is not defined.")
            return -1
        }
        return ThemeManager.get_backdrop_effect()
    }

    function setThemeColor(color) {
        if (!_isThemeMgrInitialized()) {
            console.error("ThemeManager is not defined.")
            return
        }

        var hex = null

        if (typeof color === "string") {
            hex = color
        }

        else if (typeof color === "object" && color.r !== undefined) {
            hex = color.toString()
        }
        else {
            console.error("Invalid color format:", color)
            return
        }

        // 非法色不落盘也不污染 primaryColor（ADR-714）
        if (!ThemeManager.set_theme_color(hex)) {
            console.error("Invalid color format:", color)
            return
        }
        Utils.primaryColor = hex
    }

    function getThemeColor() {
        if (!_isThemeMgrInitialized())
            return "transparent"

        let hex = ThemeManager.get_theme_color()

        if (typeof hex !== "string" || hex.length < 6)
            return "transparent"

        let color = Qt.color(hex)
        if (color === undefined)
            return "transparent"

        return color
    }

    function getTheme() {
        if (!_isThemeMgrInitialized()) {
            // 无管理器（组件预览/退出期绑定重算）静默回退当前主题，
            // 不刷 console.error 噪声（ADR-653）
            return currentTheme && currentTheme.isDark ? mode.Dark : mode.Light
        }
        return ThemeManager.get_theme_name()
    }

    function toggleMode() {
        if (!_isThemeMgrInitialized()) {
            console.error("ThemeManager is not defined.")
            return -1
        }
        let theme_mode;
        if (!currentTheme.isDark) {
            theme_mode = mode.Dark
        } else {
            theme_mode = mode.Light
        }
        setTheme(theme_mode)
    }

    // 切换主题
    function setTheme(theme_mode) {
        if (!_isThemeMgrInitialized()) {
            console.error("ThemeManager is not defined.")
            currentTheme = Qt.createQmlObject("import '../themes'; Light {}", themeManager)
            return
        }
        if (theme_mode !== mode.Dark && theme_mode !== mode.Light && theme_mode !== mode.Auto) {
            console.error("Invalid theme mode.")
            return
        }
        ThemeManager.toggle_theme(theme_mode)

        // 获取实际的主题名称
        var themeName = ThemeManager.get_theme_name()
        if (themeName === mode.Auto) {
            themeName = ThemeManager.get_theme()
        }
        load_qml(themeName)
    }

    function load_qml(themeName) {
        if (themeName) {
            let themeObject = Qt.createQmlObject("import '../themes'; " + themeName + " {}", themeManager)
            let mode = ThemeManager.get_theme()
            if (themeObject) {
                currentTheme = themeObject
                // console.log("Switched to", mode, "mode")
            } else {
                console.error("Failed to create theme object for mode:", mode)
            }
        } else {
            console.error("Invalid theme mode:", mode)
        }
    }

    // 监听系统主题变化
    Connections {
        target: ThemeManager
        function onThemeChanged(theme) {
            load_qml(theme)
        }
        function onBackdropChanged(effect) {
            Utils.backdropEnabled = effect !== "none";
        }
        function onReducedMotionChanged(enabled) {
            Utils.reducedMotion = enabled === true;
        }
        function onTextScaleChanged(scale) {
            Utils.textScale = scale;
        }
    }
}
