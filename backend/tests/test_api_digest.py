"""GET /api/v1/digest: the same digest as `orbit digest`, as json or as markdown."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from orbit.api.app import create_app
from tests.conftest import TODAY, FakeClock
from tests.test_api import BASE, post


@pytest.fixture
def client(db_file: Path, clock: FakeClock) -> Iterator[TestClient]:
    with TestClient(create_app(db_file, clock=clock), base_url=BASE) as client:
        yield client


def test_digest_as_json(client: TestClient) -> None:
    post(client, "/api/v1/projects", {"slug": "a", "name": "A", "status": "in_progress"})
    post(
        client,
        "/api/v1/projects/a/tasks",
        {"title": "Step", "status": "planned", "assignee": "claude", "due_date": TODAY.isoformat()},
    )

    response = client.get("/api/v1/digest", params={"days": 5})

    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    assert (data["today"], data["days"]) == (TODAY.isoformat(), 5)
    [row] = data["projects"]
    assert row["next_step"]["title"] == "Step"
    assert [(h["title"], h["reason"], h["days"]) for h in data["hot"]] == [("Step", "due", 0)]
    assert [t["assignee"] for t in data["claude"]] == ["claude"]


def test_digest_as_markdown(client: TestClient) -> None:
    response = client.get("/api/v1/digest", params={"format": "markdown"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert response.text.startswith("# Сводка ")


def test_digest_refuses_a_strange_horizon_and_format(client: TestClient) -> None:
    assert client.get("/api/v1/digest", params={"days": -1}).status_code == 422
    assert client.get("/api/v1/digest", params={"format": "pdf"}).status_code == 422


def test_assignee_goes_through_the_api(client: TestClient) -> None:
    post(client, "/api/v1/projects", {"slug": "a", "name": "A"})
    task = post(client, "/api/v1/projects/a/tasks", {"title": "T", "assignee": "owner"})
    assert task["assignee"] == "owner"
    changed = client.patch(f"/api/v1/tasks/{task['id']}", json={"assignee": None})
    assert changed.json()["assignee"] is None
    assert client.patch(f"/api/v1/tasks/{task['id']}", json={"assignee": "x"}).status_code == 422
