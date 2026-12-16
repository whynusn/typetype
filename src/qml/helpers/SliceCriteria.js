.pragma library

/**
 * SliceCriteria — QML 侧达标参数取值单点（ADR-696）。
 *
 * 达标阈值的 0 是合法值（SpinBox from: 0，把速度设 0 即
 * 只卡击键 + 键准；后端判定 speed >= 0 恒过）。旧口径用
 * JS `||` 回退默认值：`prefs.speed_min || 100` 把落盘的 0
 * 吞成 100，用户关掉的阈值下次打开文库页无声复活，恢复
 * 进度时同样被面板值覆盖，且 save 路把复活值写回偏好、
 * 错误自我固化。
 *
 * pickDefined 只在值缺失（undefined / null）时回退，
 * 0 / false / "" 都是用户显式设置，原样保留。所有达标
 * 参数的回读 / 恢复取值一律走本函数，不再写 `||` 回退。
 */

function pickDefined(value, fallback) {
    return value === undefined || value === null || value !== value
        ? fallback : value;
}
