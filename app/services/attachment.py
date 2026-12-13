"""Attachment service for file uploads and downloads."""

import contextlib
import os
import uuid
from pathlib import Path

import aiofiles
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundError, ValidationError
from app.models.attachment import Attachment
from app.models.user import User
from app.repositories.attachment import AttachmentRepository
from app.repositories.task import TaskRepository
from app.services.access import require_membership
from app.services.note import NoteService


class AttachmentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AttachmentRepository(session)
        self.task_repo = TaskRepository(session)
        self.notes = NoteService(session)

    async def _check_access(
        self, user: User, task_id: uuid.UUID | None, note_id: uuid.UUID | None, *, write: bool
    ) -> None:
        if bool(task_id) == bool(note_id):
            raise ValidationError("Choose exactly one task or note.")
        if task_id:
            task = await self.task_repo.get(task_id)
            if not task:
                raise NotFoundError("Task not found.")
            await require_membership(self.session, task.workspace_id, user.id, write=write)
        elif note_id:
            note = await self.notes.get_note(note_id, user)
            if write and note.user_id != user.id:
                raise NotFoundError("Note not found.")

    async def save_file(
        self,
        uploader: User,
        filename: str,
        content: bytes,
        mime_type: str,
        task_id: uuid.UUID | None = None,
        note_id: uuid.UUID | None = None,
    ) -> Attachment:
        await self._check_access(uploader, task_id, note_id, write=True)
        filename = Path(filename.replace("\\", "/")).name
        if len(mime_type) > 127:
            raise ValidationError("Invalid media type.")
        if not filename or len(filename) > 255:
            raise ValidationError("Invalid filename.")

        if len(content) > settings.max_upload_size_bytes:
            raise ValidationError(
                f"File size exceeds maximum allowed limit of {settings.MAX_UPLOAD_SIZE_MB} MB."
            )

        upload_dir = Path(settings.UPLOAD_DIR)
        upload_dir.mkdir(parents=True, exist_ok=True)

        unique_filename = uuid.uuid4().hex
        file_path = upload_dir / unique_filename

        async with aiofiles.open(file_path, "wb") as f:
            await f.write(content)

        return await self.repo.create(
            uploader_id=uploader.id,
            task_id=task_id,
            note_id=note_id,
            filename=filename,
            file_path=str(file_path),
            mime_type=mime_type,
            file_size_bytes=len(content),
        )

    async def get_attachment(self, attachment_id: uuid.UUID, user: User) -> Attachment:
        attachment = await self.repo.get_with_uploader(attachment_id)
        if not attachment:
            raise NotFoundError("Attachment not found.")
        await self._check_access(user, attachment.task_id, attachment.note_id, write=False)
        return attachment

    async def delete_attachment(self, attachment_id: uuid.UUID, user: User) -> None:
        attachment = await self.get_attachment(attachment_id, user)
        if attachment.uploader_id != user.id:
            raise NotFoundError("Attachment not found.")
        await self._check_access(user, attachment.task_id, attachment.note_id, write=True)
        if os.path.exists(attachment.file_path):
            with contextlib.suppress(OSError):
                os.remove(attachment.file_path)
        await self.repo.delete(attachment)
