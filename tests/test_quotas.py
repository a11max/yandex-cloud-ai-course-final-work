from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.config import settings
from app.database import init_db, transaction
from app.quotas import period_bounds, reserve_request
from app.security import hash_password


def test_period_bounds_use_configured_timezone():
    start, end = period_bounds("day", datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc))
    assert start < end
    assert (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() in {23 * 3600, 24 * 3600, 25 * 3600}


def test_request_reservation_enforces_user_daily_limit(tmp_path):
    old_path = settings.database_path
    object.__setattr__(settings, "database_path", tmp_path / "test.db")
    try:
        init_db()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with transaction(immediate=True) as conn:
            cursor = conn.execute(
                "INSERT INTO users(login,display_name,password_hash,must_change_password,is_active,daily_limit,monthly_limit,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                ("testuser", "Test User", hash_password("a-very-long-test-password"), 0, 1, 1, 10, now, now),
            )
            user_id = cursor.lastrowid
        request_id = reserve_request(user_id, None)
        assert request_id
        with pytest.raises(HTTPException) as exc:
            reserve_request(user_id, None)
        assert exc.value.status_code == 429
        assert "суточная" in str(exc.value.detail).lower()
    finally:
        object.__setattr__(settings, "database_path", old_path)
