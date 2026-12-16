from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import transaction, query_one
from app.security import hash_token, new_token, verify_password

SESSION_COOKIE = "rag_session"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _client_identifier(request: Request, login: str) -> str:
    remote = request.client.host if request.client else "unknown"
    return hash_token(f"{login.casefold()}|{remote}")


def authenticate(login: str, password: str, request: Request) -> JSONResponse:
    normalized = login.strip().casefold()
    if not normalized or not password:
        raise HTTPException(status_code=400, detail="Укажите логин и пароль")
    ident = _client_identifier(request, normalized)
    now = _now()
    window_start = _iso(now - timedelta(minutes=settings.login_window_minutes))
    session_token = None
    csrf_token = None
    user_data = None
    with transaction(immediate=True) as conn:
        prune_before = _iso(now - timedelta(days=30))
        conn.execute("DELETE FROM login_attempts WHERE attempted_at<?", (prune_before,))
        conn.execute("DELETE FROM sessions WHERE (revoked_at IS NOT NULL AND revoked_at<?) OR expires_at<?", (prune_before, _iso(now - timedelta(days=1))))
        failed = conn.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE identifier_hash=? AND success=0 AND attempted_at>=?",
            (ident, window_start),
        ).fetchone()[0]
        if int(failed) >= settings.max_login_attempts:
            raise HTTPException(status_code=429, detail="Слишком много неудачных попыток входа. Попробуйте позже")
        user = conn.execute(
            "SELECT * FROM users WHERE login=? COLLATE NOCASE",
            (normalized,),
        ).fetchone()
        valid = bool(user and user["is_active"] and verify_password(user["password_hash"], password))
        conn.execute(
            "INSERT INTO login_attempts(identifier_hash,success,attempted_at) VALUES(?,?,?)",
            (ident, 1 if valid else 0, _iso(now)),
        )
        if valid:
            session_token = new_token()
            csrf_token = new_token()
            expires = now + timedelta(hours=settings.session_absolute_hours)
            conn.execute(
                "INSERT INTO sessions(user_id,token_hash,csrf_hash,created_at,last_seen_at,expires_at) VALUES(?,?,?,?,?,?)",
                (user["id"], hash_token(session_token), hash_token(csrf_token), _iso(now), _iso(now), _iso(expires)),
            )
            conn.execute(
                "INSERT INTO audit_events(actor_user_id,event_type,subject,details,created_at) VALUES(?,?,?,?,?)",
                (user["id"], "login", user["login"], "successful login", _iso(now)),
            )
            user_data = {
                "login": user["login"],
                "display_name": user["display_name"],
                "must_change_password": bool(user["must_change_password"]),
            }
    if not user_data:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    response = JSONResponse({"ok": True, "csrf_token": csrf_token, "user": user_data})
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=settings.session_absolute_hours * 3600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=settings.cookie_path,
    )
    return response


def get_session(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    now = _now()
    session = query_one(
        "SELECT s.id AS session_id,s.user_id,s.csrf_hash,s.created_at,s.last_seen_at,s.expires_at,"
        "u.login,u.display_name,u.is_active,u.must_change_password "
        "FROM sessions s JOIN users u ON u.id=s.user_id "
        "WHERE s.token_hash=? AND s.revoked_at IS NULL",
        (hash_token(token),),
    )
    if not session or not session["is_active"]:
        raise HTTPException(status_code=401, detail="Сессия недействительна")
    expires = datetime.fromisoformat(session["expires_at"])
    last_seen = datetime.fromisoformat(session["last_seen_at"])
    if expires <= now or last_seen + timedelta(minutes=settings.session_idle_minutes) <= now:
        revoke_session(int(session["session_id"]))
        raise HTTPException(status_code=401, detail="Сессия истекла. Войдите снова")
    with transaction() as conn:
        conn.execute("UPDATE sessions SET last_seen_at=? WHERE id=?", (_iso(now), session["session_id"]))
    return session


def issue_csrf(session_id: int) -> str:
    token = new_token()
    with transaction() as conn:
        conn.execute("UPDATE sessions SET csrf_hash=? WHERE id=?", (hash_token(token), session_id))
    return token


def require_csrf(request: Request, session) -> None:
    from app.security import constant_time_equal
    provided = request.headers.get("x-csrf-token", "")
    if not provided or not constant_time_equal(hash_token(provided), session["csrf_hash"]):
        raise HTTPException(status_code=403, detail="Проверка CSRF не пройдена")


def revoke_session(session_id: int) -> None:
    with transaction() as conn:
        conn.execute("UPDATE sessions SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (_iso(_now()), session_id))


def logout_response(session_id: int) -> JSONResponse:
    revoke_session(session_id)
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path=settings.cookie_path, secure=settings.secure_cookies, httponly=True, samesite="lax")
    return response
