"""Semantic style registry: groups, roles and variable aliases (Qt-free core)."""
from .groups import (
    CUSTOM_GROUP,
    GROUP_LABELS,
    GROUP_ORDER,
    GROUPS,
    GROUPS_BY_KEY,
    StyleGroup,
    group_help,
    group_label,
)
from .roles import (
    BY_VARIABLE,
    ROLE_ROWS,
    TOKEN_ROLES,
    RoleMeta,
    group_for_key,
    group_for_variable,
    group_rank,
    role_for_key,
    role_for_variable,
    role_meta,
)

__all__ = [
    "CUSTOM_GROUP", "GROUP_LABELS", "GROUP_ORDER", "GROUPS", "GROUPS_BY_KEY",
    "StyleGroup", "group_help", "group_label",
    "BY_VARIABLE", "ROLE_ROWS", "TOKEN_ROLES", "RoleMeta", "group_for_key",
    "group_for_variable", "group_rank", "role_for_key", "role_for_variable",
    "role_meta",
]
