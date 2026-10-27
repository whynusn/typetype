"""OTT Repo ott-script AST 安全检查（薄转发）。

实现已抽至 ``ott_sdk.script_safety``（Phase 3b-part13），语义零改动；
本模块只转发，供旧调用方与旧测试继续导入（旧测试另直接导入
``_resolve_call_target``，故一并转发）。
"""

from __future__ import annotations

from ..ott_sdk.script_safety import (
    ALLOWED_MODULES,
    BANNED_ATTRIBUTE_CALLS,
    BANNED_BUILTIN_CALLS,
    BANNED_DUNDER_ATTRIBUTES,
    BANNED_FROM_IMPORTS,
    BANNED_IMPORTS,
    JsonMap,
    JsonValue,
    ValidationIssue,
    ValidationReport,
    _CallTarget,
    _collect_assignments,
    _collect_import_aliases,
    _literal_str,
    _resolve_call_target,
    _validate_attribute_access,
    _validate_call,
    _validate_dynamic_import,
    _validate_from_import,
    _validate_import,
    validate_script_source,
)

__all__ = [
    "ALLOWED_MODULES",
    "BANNED_ATTRIBUTE_CALLS",
    "BANNED_BUILTIN_CALLS",
    "BANNED_DUNDER_ATTRIBUTES",
    "BANNED_FROM_IMPORTS",
    "BANNED_IMPORTS",
    "JsonMap",
    "JsonValue",
    "ValidationIssue",
    "ValidationReport",
    "_CallTarget",
    "_collect_assignments",
    "_collect_import_aliases",
    "_literal_str",
    "_resolve_call_target",
    "_validate_attribute_access",
    "_validate_call",
    "_validate_dynamic_import",
    "_validate_from_import",
    "_validate_import",
    "validate_script_source",
]
