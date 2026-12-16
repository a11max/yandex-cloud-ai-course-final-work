from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.config import settings
from app.database import transaction, query_one


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).isoformat(timespec="seconds")


def period_bounds(kind: str, now: datetime | None = None) -> tuple[str, str]:
    local = (now or utc_now()).astimezone(settings.timezone)
    if kind == "day":
        start_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
        end_local = start_local + timedelta(days=1)
    elif kind == "month":
        start_local = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if start_local.month == 12:
            end_local = start_local.replace(year=start_local.year + 1, month=1)
        else:
            end_local = start_local.replace(month=start_local.month + 1)
    else:
        raise ValueError("kind must be 'day' or 'month'")
    return start_local.astimezone(timezone.utc).isoformat(), end_local.astimezone(timezone.utc).isoformat()


def usage_summary(user_id: int) -> dict:
    day_start, day_end = period_bounds("day")
    month_start, month_end = period_bounds("month")
    user = query_one(
        "SELECT daily_limit, monthly_limit, monthly_token_limit FROM users WHERE id=?",
        (user_id,),
    )
    if not user:
        raise HTTPException(status_code=401, detail="Учётная запись не найдена")
    day = query_one(
        "SELECT COUNT(*) AS requests FROM usage_events WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, day_start, day_end),
    )
    month = query_one(
        "SELECT COUNT(*) AS requests, COALESCE(SUM(total_tokens),0) AS tokens FROM usage_events WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, month_start, month_end),
    )
    return {
        "daily": {"used": int(day["requests"]), "limit": int(user["daily_limit"])},
        "monthly": {"used": int(month["requests"]), "limit": int(user["monthly_limit"])},
        "tokens": {
            "used": int(month["tokens"]),
            "limit": int(user["monthly_token_limit"]) if user["monthly_token_limit"] is not None else None,
        },
    }


def reserve_request(user_id: int, conversation_id: str | None) -> str:
    """Atomically checks quotas/rate limits and records an accepted API attempt."""
    now = utc_now()
    now_s = iso(now)
    day_start, day_end = period_bounds("day", now)
    month_start, month_end = period_bounds("month", now)
    minute_start = iso(now - timedelta(minutes=1))
    hour_start = iso(now - timedelta(hours=1))
    stale_before = iso(now - timedelta(minutes=settings.pending_request_timeout_minutes))
    request_id = str(uuid4())

    with transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE usage_events SET status='interrupted', finished_at=?, error_code='stale_request' "
            "WHERE status='pending' AND created_at<?",
            (now_s, stale_before),
        )
        user = conn.execute(
            "SELECT daily_limit, monthly_limit, monthly_token_limit FROM users WHERE id=? AND is_active=1",
            (user_id,),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=403, detail="Учётная запись заблокирована")

        counts = conn.execute(
            "SELECT "
            "SUM(CASE WHEN created_at>=? AND created_at<? THEN 1 ELSE 0 END) AS daily_count, "
            "SUM(CASE WHEN created_at>=? AND created_at<? THEN 1 ELSE 0 END) AS monthly_count, "
            "SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END) AS minute_count, "
            "SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END) AS hour_count, "
            "SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending_count, "
            "SUM(CASE WHEN created_at>=? AND created_at<? THEN total_tokens ELSE 0 END) AS month_tokens "
            "FROM usage_events WHERE user_id=?",
            (day_start, day_end, month_start, month_end, minute_start, hour_start, month_start, month_end, user_id),
        ).fetchone()
        daily_used = int(counts["daily_count"] or 0)
        monthly_used = int(counts["monthly_count"] or 0)
        minute_used = int(counts["minute_count"] or 0)
        hour_used = int(counts["hour_count"] or 0)
        pending = int(counts["pending_count"] or 0)
        tokens_used = int(counts["month_tokens"] or 0)

        if daily_used >= int(user["daily_limit"]):
            raise HTTPException(status_code=429, detail="Исчерпана суточная квота запросов")
        if monthly_used >= int(user["monthly_limit"]):
            raise HTTPException(status_code=429, detail="Исчерпана месячная квота запросов")
        token_limit = user["monthly_token_limit"]
        if token_limit is not None and tokens_used >= int(token_limit):
            raise HTTPException(status_code=429, detail="Исчерпана месячная квота токенов")
        if minute_used >= settings.rate_limit_per_minute:
            raise HTTPException(status_code=429, detail="Слишком много запросов. Повторите попытку позже")
        if hour_used >= settings.rate_limit_per_hour:
            raise HTTPException(status_code=429, detail="Превышено часовое ограничение частоты запросов")
        if pending >= settings.max_concurrent_requests_per_user:
            raise HTTPException(status_code=429, detail="У вас уже выполняется запрос. Дождитесь ответа")

        if settings.global_monthly_request_limit > 0:
            global_count = conn.execute(
                "SELECT COUNT(*) FROM usage_events WHERE created_at>=? AND created_at<?",
                (month_start, month_end),
            ).fetchone()[0]
            if int(global_count) >= settings.global_monthly_request_limit:
                raise HTTPException(status_code=503, detail="Достигнут общий месячный лимит сервиса")
        if settings.global_monthly_token_limit > 0:
            global_tokens = conn.execute(
                "SELECT COALESCE(SUM(total_tokens),0) FROM usage_events WHERE created_at>=? AND created_at<?",
                (month_start, month_end),
            ).fetchone()[0]
            if int(global_tokens) >= settings.global_monthly_token_limit:
                raise HTTPException(status_code=503, detail="Достигнут общий лимит токенов сервиса")

        conn.execute(
            "INSERT INTO usage_events(request_id,user_id,conversation_id,status,model,created_at) VALUES(?,?,?,?,?,?)",
            (request_id, user_id, conversation_id, "pending", settings.model, now_s),
        )
    return request_id


def finish_request(
    request_id: str,
    *,
    status: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    duration_ms: int | None = None,
    error_code: str | None = None,
) -> None:
    now_s = iso()
    in_tokens = max(0, int(input_tokens or 0))
    out_tokens = max(0, int(output_tokens or 0))
    with transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE usage_events SET status=?, input_tokens=?, output_tokens=?, total_tokens=?, "
            "duration_ms=?, error_code=?, finished_at=? WHERE request_id=?",
            (status, in_tokens, out_tokens, in_tokens + out_tokens, duration_ms, error_code, now_s, request_id),
        )
