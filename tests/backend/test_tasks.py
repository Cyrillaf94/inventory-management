"""
Tests for tasks API endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_tasks():
    """Tasks are kept in memory; isolate each test."""
    main.tasks.clear()
    yield
    main.tasks.clear()


def create(client, **overrides):
    payload = {"title": "Review Q4 stock", "priority": "high", "dueDate": "2025-12-01", **overrides}
    return client.post("/api/tasks", json=payload)


class TestTasksEndpoints:
    """Test suite for task endpoints."""

    def test_no_tasks_initially(self, client):
        """Test that the task list starts empty."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Test creating a task returns it as pending with a string id."""
        response = create(client, title="  Approve Tokyo orders  ")
        assert response.status_code == 201

        task = response.json()
        assert task["title"] == "Approve Tokyo orders"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-12-01"
        assert task["status"] == "pending"
        # Must not collide with the client's built-in demo task ids (1, 2, 3...).
        assert isinstance(task["id"], str) and not task["id"].isdigit()

    def test_tasks_listed_newest_first(self, client):
        """Test created tasks are listed newest first."""
        first = create(client, title="First").json()
        second = create(client, title="Second").json()

        assert [t["id"] for t in client.get("/api/tasks").json()] == [second["id"], first["id"]]

    def test_default_priority(self, client):
        """Test priority defaults to medium."""
        response = client.post("/api/tasks", json={"title": "No priority", "dueDate": "2025-12-01"})
        assert response.json()["priority"] == "medium"

    @pytest.mark.parametrize("payload", [
        {"title": "   ", "dueDate": "2025-12-01"},
        {"title": "Bad priority", "priority": "urgent", "dueDate": "2025-12-01"},
        {"title": "No due date"},
    ])
    def test_create_task_validation(self, client, payload):
        """Test invalid tasks are rejected."""
        assert client.post("/api/tasks", json=payload).status_code == 422
        assert client.get("/api/tasks").json() == []

    def test_toggle_task(self, client):
        """Test toggling flips status between pending and completed."""
        task_id = create(client).json()["id"]

        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "completed"
        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "pending"

    def test_delete_task(self, client):
        """Test deleting a task removes it."""
        keep = create(client, title="Keep").json()
        drop = create(client, title="Drop").json()

        response = client.delete(f"/api/tasks/{drop['id']}")
        assert response.status_code == 200
        assert [t["id"] for t in client.get("/api/tasks").json()] == [keep["id"]]

    @pytest.mark.parametrize("method", ["patch", "delete"])
    def test_unknown_task_returns_404(self, client, method):
        """Test toggling or deleting a missing task returns 404."""
        response = getattr(client, method)("/api/tasks/task-missing")
        assert response.status_code == 404
