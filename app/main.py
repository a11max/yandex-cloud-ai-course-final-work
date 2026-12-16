from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import authenticate, get_session, issue_csrf, logout_response
from app.config import ROOT_DIR, settings
from app.database import init_db, query_all, query_one, transaction
from app.quotas import finish_request, reserve_request, usage_summary
from app.rag_service import ask_stream
from app.security import hash_password, verify_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("rag_web_assistant")

app = FastAPI(title=settings.app_name, docs_url=None, redoc_url=None, openapi_url=None)
STATIC = ROOT_DIR / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class LoginPayload(BaseModel):
    login: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class ChatPayload(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: str | None = Field(default=None, max_length=64)


class ConversationPayload(BaseModel):
    title: str = Field(default="Новый диалог", min_length=1, max_length=120)


class PasswordPayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


def _session(request: Request):
    session = get_session(request)
    allowed_during_password_change = {"/api/me", "/api/password", "/api/logout"}
    if session["must_change_password"] and request.url.path not in allowed_during_password_change:
        raise HTTPException(status_code=403, detail="Перед началом работы необходимо изменить временный пароль")
    return session


def _csrf(request: Request, session) -> None:
    provided = request.headers.get("x-csrf-token", "")
    # Compare hashes rather than accepting a CSRF token stored in browser cookies.
    from app.security import constant_time_equal, hash_token
    if not provided or not constant_time_equal(hash_token(provided), session["csrf_hash"]):
        raise HTTPException(status_code=403, detail="Проверка CSRF не пройдена. Обновите страницу")


def _owned_conversation(conversation_id: str, user_id: int):
    row = query_one("SELECT * FROM conversations WHERE id=? AND user_id=?", (conversation_id, user_id))
    if not row:
        raise HTTPException(status_code=404, detail="Диалог не найден")
    return row


@app.get("/health")
def health():
    return {"status": "ok", "service": "rag-web-assistant"}


def _render_page(filename: str) -> HTMLResponse:
    # Nginx strips APP_BASE_PATH before proxying; the HTML base element makes
    # all static assets, API calls and redirects remain below that prefix.
    html = (STATIC / filename).read_text(encoding="utf-8")
    html = html.replace("__APP_BASE_PATH__", settings.app_base_path)
    return HTMLResponse(html)


@app.get("/")
def home():
    return _render_page("index.html")


@app.get("/login")
def login_page():
    return _render_page("login.html")


@app.post("/api/login")
def api_login(payload: LoginPayload, request: Request):
    return authenticate(payload.login, payload.password, request)


@app.get("/api/me")
def api_me(request: Request):
    session = _session(request)
    csrf = issue_csrf(int(session["session_id"]))
    return {
        "user": {
            "login": session["login"],
            "display_name": session["display_name"],
            "must_change_password": bool(session["must_change_password"]),
        },
        "csrf_token": csrf,
        "usage": usage_summary(int(session["user_id"])),
        "timezone": settings.app_timezone,
    }


@app.post("/api/logout")
def api_logout(request: Request):
    session = _session(request)
    _csrf(request, session)
    return logout_response(int(session["session_id"]))


@app.post("/api/password")
def api_password(payload: PasswordPayload, request: Request):
    session = _session(request)
    _csrf(request, session)
    user = query_one("SELECT password_hash FROM users WHERE id=?", (session["user_id"],))
    if not user or not verify_password(user["password_hash"], payload.current_password):
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    new_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE users SET password_hash=?, must_change_password=0, updated_at=? WHERE id=?",
            (new_hash, now, session["user_id"]),
        )
        conn.execute(
            "UPDATE sessions SET revoked_at=? WHERE user_id=? AND id<>? AND revoked_at IS NULL",
            (now, session["user_id"], session["session_id"]),
        )
        conn.execute(
            "INSERT INTO audit_events(actor_user_id,event_type,subject,details,created_at) VALUES(?,?,?,?,?)",
            (session["user_id"], "password_changed", session["login"], "password changed by user", now),
        )
    return {"ok": True, "message": "Пароль изменён"}


@app.get("/api/conversations")
def api_conversations(request: Request):
    session = _session(request)
    rows = query_all(
        "SELECT id,title,created_at,updated_at FROM conversations WHERE user_id=? ORDER BY updated_at DESC LIMIT 100",
        (session["user_id"],),
    )
    return {"items": [dict(row) for row in rows]}


@app.post("/api/conversations")
def api_create_conversation(payload: ConversationPayload, request: Request):
    session = _session(request)
    _csrf(request, session)
    conversation_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction() as conn:
        conn.execute(
            "INSERT INTO conversations(id,user_id,title,created_at,updated_at) VALUES(?,?,?,?,?)",
            (conversation_id, session["user_id"], payload.title.strip() or "Новый диалог", now, now),
        )
    return {"id": conversation_id, "title": payload.title}


@app.get("/api/conversations/{conversation_id}/messages")
def api_messages(conversation_id: str, request: Request):
    session = _session(request)
    _owned_conversation(conversation_id, int(session["user_id"]))
    rows = query_all(
        "SELECT role,content,sources_json,created_at FROM messages WHERE conversation_id=? AND user_id=? ORDER BY id",
        (conversation_id, session["user_id"]),
    )
    items = []
    for row in rows:
        try:
            sources = json.loads(row["sources_json"] or "[]")
        except json.JSONDecodeError:
            sources = []
        items.append({"role": row["role"], "content": row["content"], "sources": sources, "created_at": row["created_at"]})
    return {"items": items}


@app.delete("/api/conversations/{conversation_id}")
def api_delete_conversation(conversation_id: str, request: Request):
    session = _session(request)
    _csrf(request, session)
    conversation = _owned_conversation(conversation_id, int(session["user_id"]))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with transaction() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id=? AND user_id=?",
            (conversation_id, session["user_id"]),
        )
        if cursor.rowcount != 1:
            raise HTTPException(status_code=404, detail="Диалог не найден")
        conn.execute(
            "INSERT INTO audit_events(actor_user_id,event_type,subject,details,created_at) VALUES(?,?,?,?,?)",
            (session["user_id"], "conversation_deleted", conversation["title"], conversation_id, now),
        )
    return {"ok": True}


@app.post("/api/chat")
def api_chat(payload: ChatPayload, request: Request):
    session = _session(request)
    _csrf(request, session)
    question = payload.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Введите вопрос")
    if len(question) > settings.max_input_characters:
        raise HTTPException(status_code=413, detail=f"Сообщение превышает {settings.max_input_characters} символов")

    user_id = int(session["user_id"])
    user_context = str(session["display_name"] or session["login"] or "")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if payload.conversation_id:
        conversation = _owned_conversation(payload.conversation_id, user_id)
        conversation_id = payload.conversation_id
        previous_response_id = conversation["last_response_id"]
    else:
        conversation_id = str(uuid4())
        previous_response_id = None
        with transaction() as conn:
            conn.execute(
                "INSERT INTO conversations(id,user_id,title,created_at,updated_at) VALUES(?,?,?,?,?)",
                (conversation_id, user_id, question[:80], now, now),
            )

    request_id = reserve_request(user_id, conversation_id)
    with transaction() as conn:
        conn.execute(
            "INSERT INTO messages(conversation_id,user_id,role,content,created_at) VALUES(?,?,?,?,?)",
            (conversation_id, user_id, "user", question, now),
        )
        conn.execute(
            "UPDATE conversations SET title=CASE WHEN title='Новый диалог' THEN ? ELSE title END, updated_at=? WHERE id=? AND user_id=?",
            (question[:80], now, conversation_id, user_id),
        )

    def sse(event_name: str, data: dict) -> str:
        return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def stream_events():
        started = time.monotonic()
        finished = False
        input_tokens = 0
        output_tokens = 0
        try:
            yield sse("status", {"text": "Подготавливаю запрос"})
            for event in ask_stream(question, previous_response_id=previous_response_id, user_context=user_context):
                kind = event.get("kind")
                if kind == "status":
                    yield sse("status", {"text": event.get("text", "Обрабатываю запрос")})
                elif kind == "delta":
                    yield sse("delta", {"text": event.get("text", "")})
                elif kind == "complete":
                    result = event["result"]
                    input_tokens = int(result.get("input_tokens", 0))
                    output_tokens = int(result.get("output_tokens", 0))
                    duration_ms = int((time.monotonic() - started) * 1000)
                    finish_request(
                        request_id,
                        status="success",
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        duration_ms=duration_ms,
                    )
                    finished = True
                    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    sources = result.get("sources", [])
                    with transaction() as conn:
                        conn.execute(
                            "INSERT INTO messages(conversation_id,user_id,role,content,sources_json,created_at) VALUES(?,?,?,?,?,?)",
                            (conversation_id, user_id, "assistant", result["text"], json.dumps(sources, ensure_ascii=False), finished_at),
                        )
                        conn.execute(
                            "UPDATE conversations SET last_response_id=?,updated_at=? WHERE id=? AND user_id=?",
                            (result.get("response_id"), finished_at, conversation_id, user_id),
                        )
                    yield sse("done", {
                        "conversation_id": conversation_id,
                        "answer": result["text"],
                        "sources": sources,
                        "usage": {
                            "input_tokens": input_tokens,
                            "output_tokens": output_tokens,
                            "total_tokens": input_tokens + output_tokens,
                        },
                        "quota": usage_summary(user_id),
                    })
                    return
            if not finished:
                raise RuntimeError("Агент не вернул итоговый ответ")
        except Exception as exc:
            logger.exception("Agent request failed; request_id=%s user_id=%s", request_id, user_id)
            if not finished:
                finish_request(
                    request_id,
                    status="error",
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_code=type(exc).__name__[:80],
                )
                finished = True
            message = str(exc).strip() or "Не удалось завершить запрос. Попробуйте позже."
            yield sse("error", {"message": message})
        finally:
            if not finished:
                try:
                    finish_request(
                        request_id,
                        status="interrupted",
                        duration_ms=int((time.monotonic() - started) * 1000),
                        error_code="client_disconnected",
                    )
                except Exception:
                    logger.exception("Could not mark interrupted request; request_id=%s", request_id)

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
