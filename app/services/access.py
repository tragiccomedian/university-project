"""Access checks for resources whose workspace is resolved from the database."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, PermissionDeniedError
from app.models.workspace_member import WorkspaceMember
from app.repositories.workspace import WorkspaceMemberRepository


async def require_membership(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, *, write: bool = False
) -> WorkspaceMember:
    member = await WorkspaceMemberRepository(session).get_membership(workspace_id, user_id)
    if not member or member.status != "active":
        raise NotFoundError("Workspace not found.")
    if write and member.role not in ("member", "admin", "owner"):
        raise PermissionDeniedError("Workspace membership with write access is required.")
    return member
