"""API regression tests against an isolated, migrated PostgreSQL database."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.core.config import settings

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="Set TEST_DATABASE_URL for PostgreSQL tests"
)


async def register(client: AsyncClient) -> str:
    name = uuid4().hex
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "username": name,
            "display_name": name,
            "email": f"{name}@example.com",
            "password": "TestPassword123",
        },
    )
    assert response.status_code == 201, response.text
    return "Bearer " + response.json()["access_token"]


async def create(client: AsyncClient, path: str, **fields: object) -> str:
    response = await client.post(path, json=fields)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def workspace(client: AsyncClient) -> str:
    ws_id = await create(client, "/api/v1/workspaces", name="Team", slug=uuid4().hex)
    return f"/api/v1/workspaces/{ws_id}"


async def test_task_scope_and_updates(client: AsyncClient) -> None:
    client.headers["Authorization"] = await register(client)
    ws = await workspace(client)
    other = await workspace(client)
    project = await create(client, ws + "/projects", name="Project")
    label = await create(client, ws + "/labels", name="Label")
    task = await create(
        client,
        ws + "/tasks",
        project_id=project,
        title="Task",
        label_ids=[label, label],
        due_date="2027-01-01",
    )
    path = f"{ws}/tasks/{task}"
    assert len((await client.get(path)).json()["labels"]) == 1
    response = await client.patch(path, json={"version": 1, "start_date": "2027-02-01"})
    assert response.status_code == 422
    patch = {"version": 1, "status": "done"}
    assert (await client.patch(path, json=patch)).json()["version"] == 2
    assert (await client.patch(path, json=patch)).status_code == 409
    assert (await client.get(path + "/activity")).json()
    assert (await client.get(f"{other}/tasks/{task}/activity")).json() == []
    comment = await create(client, path + "/comments", content="Hello")
    assert (await client.delete(f"{other}/tasks/{task}/comments/{comment}")).status_code == 404
    ms = await create(client, f"{ws}/projects/{project}/milestones", title="Release")
    assert (await client.delete(f"{other}/projects/{project}/milestones/{ms}")).status_code == 404
    client.headers["Authorization"] = await register(client)
    manual = {"task_id": task, "started_at": "2026-01-01T10:00Z", "ended_at": "2026-01-01T11:00Z"}
    assert (await client.post("/api/v1/time-entries", json=manual)).status_code == 404


async def test_private_attachment(
    client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    owner = await register(client)
    client.headers["Authorization"] = owner
    note = await create(client, "/api/v1/notes", title="Private")
    response = await client.post(
        "/api/v1/attachments", data={"note_id": note}, files={"file": ("note.txt", b"private")}
    )
    assert response.status_code == 201, response.text
    path = "/api/v1/attachments/" + response.json()["id"]
    del client.headers["Authorization"]
    assert (await client.get(path)).status_code == 401
    assert (await client.delete(path)).status_code == 401
    client.headers["Authorization"] = await register(client)
    assert (await client.get(path)).status_code == 404
    assert (await client.delete(path)).status_code == 404
    client.headers["Authorization"] = owner
    assert (await client.get(path)).content == b"private"
    assert (await client.delete(path)).status_code == 204
