"""Comment repository."""

import uuid

from sqlalchemy.orm import selectinload

from app.models.comment import Comment
from app.models.task import Task
from app.repositories.base import BaseRepository


class CommentRepository(BaseRepository[Comment]):
    model = Comment

    async def get_scoped(
        self, workspace_id: uuid.UUID, task_id: uuid.UUID, comment_id: uuid.UUID
    ) -> Comment | None:
        query = (
            self._base_query()
            .join(Task)
            .where(
                Comment.id == comment_id,
                Comment.task_id == task_id,
                Task.workspace_id == workspace_id,
                Task.deleted_at.is_(None),
            )
        )
        return (await self.session.execute(query)).scalar_one_or_none()

    async def list_by_task(self, task_id: uuid.UUID) -> list[Comment]:
        query = (
            self._base_query()
            .where(Comment.task_id == task_id)
            .options(selectinload(Comment.author))
            .order_by(Comment.created_at.asc())
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_with_author(self, comment_id: uuid.UUID) -> Comment | None:
        query = (
            self._base_query().where(Comment.id == comment_id).options(selectinload(Comment.author))
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
