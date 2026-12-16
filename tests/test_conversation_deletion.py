from __future__ import annotations

from datetime import datetime, timezone
import sys
import types

from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db, query_one, transaction
from app.security import hash_password

# The deletion API does not call the model. Keep this test runnable in a lightweight
# test environment where the optional OpenAI SDK has not been installed yet.
try:
    from app.main import app
except ModuleNotFoundError as exc:
    if exc.name != "openai":
        raise
    fake_openai = types.ModuleType("openai")
    fake_openai.OpenAI = type("OpenAI", (), {})
    sys.modules["openai"] = fake_openai
    from app.main import app


def _create_user(login: str, display_name: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO users(login,display_name,password_hash,must_change_password,is_active,daily_limit,monthly_limit,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (login, display_name, hash_password("test-password-1234"), 0, 1, 30, 500, now, now),
        )


def _login(client: TestClient, login: str) -> str:
    response = client.post("/api/login", json={"login": login, "password": "test-password-1234"})
    assert response.status_code == 200
    me = client.get("/api/me")
    assert me.status_code == 200
    return me.json()["csrf_token"]


def test_users_can_only_delete_their_own_conversations(tmp_path):
    old_path = settings.database_path
    object.__setattr__(settings, "database_path", tmp_path / "test.db")
    try:
        init_db()
        _create_user("owner", "Owner")
        _create_user("other", "Other")

        with TestClient(app) as owner_client, TestClient(app) as other_client:
            owner_csrf = _login(owner_client, "owner")
            other_csrf = _login(other_client, "other")

            created = owner_client.post(
                "/api/conversations",
                headers={"X-CSRF-Token": owner_csrf},
                json={"title": "Диалог для удаления"},
            )
            assert created.status_code == 200
            conversation_id = created.json()["id"]

            message_inserted = owner_client.get(f"/api/conversations/{conversation_id}/messages")
            assert message_inserted.status_code == 200
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            owner_id = query_one("SELECT id FROM users WHERE login='owner'")["id"]
            with transaction() as conn:
                conn.execute(
                    "INSERT INTO messages(conversation_id,user_id,role,content,created_at) VALUES(?,?,?,?,?)",
                    (conversation_id, owner_id, "user", "Тестовое сообщение", now),
                )

            forbidden = other_client.delete(
                f"/api/conversations/{conversation_id}",
                headers={"X-CSRF-Token": other_csrf},
            )
            assert forbidden.status_code == 404

            deleted = owner_client.delete(
                f"/api/conversations/{conversation_id}",
                headers={"X-CSRF-Token": owner_csrf},
            )
            assert deleted.status_code == 200
            assert deleted.json()["ok"] is True

            missing = owner_client.get(f"/api/conversations/{conversation_id}/messages")
            assert missing.status_code == 404

        assert query_one("SELECT id FROM conversations WHERE id=?", (conversation_id,)) is None
        assert query_one("SELECT id FROM messages WHERE conversation_id=?", (conversation_id,)) is None
        audit = query_one(
            "SELECT event_type,subject FROM audit_events WHERE event_type='conversation_deleted' ORDER BY id DESC LIMIT 1"
        )
        assert audit is not None
        assert audit["subject"] == "Диалог для удаления"
    finally:
        object.__setattr__(settings, "database_path", old_path)
