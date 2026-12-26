"""Role-based access control. Roles map to permissions; endpoints check permissions, never roles."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"  # everything, including users, providers and the audit log
    EDITOR = "editor"  # builds agents, knowledge and document projects, manages API keys
    VIEWER = "viewer"  # reads and chats with agents in the playground


class Permission(StrEnum):
    MANAGE_USERS = "users:manage"
    MANAGE_PROVIDERS = "providers:manage"
    VIEW_PROVIDERS = "providers:view"
    MANAGE_KNOWLEDGE = "knowledge:manage"
    VIEW_KNOWLEDGE = "knowledge:view"
    # Project files hold personal documents (IDs, certificates), so there is no view-only permission for viewers.
    MANAGE_DOCUMENTS = "documents:manage"
    MANAGE_AGENTS = "agents:manage"
    USE_AGENTS = "agents:use"
    MANAGE_API_KEYS = "api_keys:manage"
    VIEW_AUDIT = "audit:view"


_VIEWER = {Permission.VIEW_PROVIDERS, Permission.VIEW_KNOWLEDGE, Permission.USE_AGENTS}
_EDITOR = _VIEWER | {
    Permission.MANAGE_KNOWLEDGE,
    Permission.MANAGE_DOCUMENTS,
    Permission.MANAGE_AGENTS,
    Permission.MANAGE_API_KEYS,
}
_ADMIN = set(Permission)

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset(_VIEWER),
    Role.EDITOR: frozenset(_EDITOR),
    Role.ADMIN: frozenset(_ADMIN),
}


def permissions_for(role: str) -> frozenset[Permission]:
    try:
        return ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return frozenset()
