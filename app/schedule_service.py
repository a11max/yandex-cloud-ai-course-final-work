from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from app.config import settings

DAYS = {
    "понедельник": "Понедельник",
    "вторник": "Вторник",
    "среда": "Среда",
    "четверг": "Четверг",
    "пятница": "Пятница",
    "суббота": "Суббота",
    "воскресенье": "Воскресенье",
}


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normal(value: str) -> str:
    value = value.casefold().replace("ё", "е")
    return re.sub(r"[^0-9a-zа-я]+", "", value)


def _tokens(value: str) -> list[str]:
    value = value.casefold().replace("ё", "е")
    return re.findall(r"[0-9a-zа-я]+", value)


def _matches(value: str, query: str) -> bool:
    q = _tokens(query)
    if not q:
        return True
    v = _tokens(value)
    norm_value = _normal(value)
    for token in q:
        if token in v:
            continue
        # Permit initials and abbreviated groups, e.g. "Максименко А.Н.".
        if len(token) == 1 and any(part.startswith(token) for part in v):
            continue
        if len(token) > 2 and token in norm_value:
            continue
        return False
    return True


def _section_teacher(rows: Sequence[Sequence[Any]], header_index: int) -> str:
    # The workbook puts the teacher's full name in F:H immediately above each
    # repeated "День недели" header. Looking farther back can accidentally
    # collect subjects from the preceding teacher's last lesson rows.
    if header_index <= 0:
        return ""
    row = rows[header_index - 1]
    parts: list[str] = []
    for c in (5, 6, 7):
        value = _text(row[c] if c < len(row) else None)
        if value and value not in parts:
            parts.append(value)
    return " ".join(parts).strip()



def _time_interval(value: str) -> tuple[str, str] | None:
    match = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*[-–]\s*(\d{1,2}:\d{2})\s*", value)
    return (match.group(1), match.group(2)) if match else None


def _merge_contiguous_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge adjacent 40-minute spreadsheet slots into one class interval.

    A pair in the source workbook may occupy two consecutive rows (for example
    10:50-11:30 and 11:30-12:10). Rows are merged only when every semantic
    field and week parity match and both the time and source-row sequence are
    continuous.
    """
    merged: list[dict[str, Any]] = []
    latest_by_key: dict[tuple[Any, ...], int] = {}
    key_fields = ("section", "teacher", "day", "pair", "room", "lesson_type", "subject", "group", "parity")

    for record in records:
        interval = _time_interval(str(record.get("time", "")))
        key = tuple(record.get(field, "") for field in key_fields)
        row_no = int(record.get("source_row", 0) or 0)
        previous_index = latest_by_key.get(key)
        previous = merged[previous_index] if previous_index is not None else None
        previous_interval = _time_interval(str(previous.get("time", ""))) if previous else None

        if (previous is not None and interval is not None and previous_interval is not None
                and previous_interval[1] == interval[0]
                and int(previous.get("source_row_end", previous.get("source_row", 0))) + 1 == row_no):
            previous["time"] = f"{previous_interval[0]}-{interval[1]}"
            previous["source_row_end"] = row_no
        else:
            item = dict(record)
            item["source_row_start"] = row_no
            item["source_row_end"] = row_no
            merged.append(item)
            latest_by_key[key] = len(merged) - 1

    return merged


def parse_schedule_rows(rows: Sequence[Sequence[Any]]) -> list[dict[str, Any]]:
    """Parse the department workbook's repeated teacher timetable sections.

    Each section starts with a row whose first cell is "День недели". The
    workbook has separate odd/even discipline and group columns and does not
    contain calendar dates or a first-week parity anchor.
    """
    headers = [i for i, row in enumerate(rows) if _text(row[0] if row else "").casefold() == "день недели"]
    records: list[dict[str, Any]] = []

    for section_no, header_index in enumerate(headers, start=1):
        end_index = headers[section_no] if section_no < len(headers) else len(rows)
        section_teacher = _section_teacher(rows, header_index)
        current_day = ""

        for row_index in range(header_index + 1, end_index):
            row = rows[row_index]
            if not row:
                continue
            day_value = _text(row[0] if len(row) > 0 else "").casefold()
            if day_value in DAYS:
                current_day = DAYS[day_value]

            pair = _text(row[1] if len(row) > 1 else None) or _text(row[12] if len(row) > 12 else None)
            time_text = _text(row[2] if len(row) > 2 else None) or _text(row[11] if len(row) > 11 else None)
            if not current_day or not pair or not time_text:
                continue

            room = _text(row[3] if len(row) > 3 else None) or _text(row[10] if len(row) > 10 else None)
            lesson_type = _text(row[4] if len(row) > 4 else None) or _text(row[9] if len(row) > 9 else None)
            teacher = _text(row[5] if len(row) > 5 else None) or _text(row[8] if len(row) > 8 else None) or section_teacher
            odd_subject = _text(row[6] if len(row) > 6 else None)
            even_subject = _text(row[7] if len(row) > 7 else None)
            odd_group = _text(row[13] if len(row) > 13 else None)
            even_group = _text(row[14] if len(row) > 14 else None)

            common = {
                "section_teacher": section_teacher,
                "teacher": teacher or section_teacher or "не указан",
                "day": current_day,
                "pair": pair,
                "time": time_text,
                "room": room or "не указана",
                "lesson_type": lesson_type or "не указан",
                "source_row": row_index + 1,
                "section": section_no,
            }
            odd_record = ({**common, "subject": odd_subject, "group": odd_group or "не указана", "parity": "нечётная"}
                          if odd_subject else None)
            even_record = ({**common, "subject": even_subject, "group": even_group or "не указана", "parity": "чётная"}
                           if even_subject else None)

            if odd_record and even_record:
                compare_fields = ("teacher", "day", "pair", "time", "room", "lesson_type", "subject", "group")
                if all(odd_record[k] == even_record[k] for k in compare_fields):
                    records.append({**odd_record, "parity": "каждую неделю"})
                else:
                    records.extend([odd_record, even_record])
            elif odd_record:
                records.append(odd_record)
            elif even_record:
                records.append(even_record)

    return _merge_contiguous_records(records)


@lru_cache(maxsize=4)
def _load_cached(path_text: str, mtime_ns: int, size: int) -> tuple[dict[str, Any], ...]:
    del mtime_ns, size  # Included in the cache key to invalidate after file changes.
    from openpyxl import load_workbook

    path = Path(path_text)
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[workbook.sheetnames[0]]
        rows = list(worksheet.iter_rows(values_only=True))
    finally:
        workbook.close()
    return tuple(parse_schedule_rows(rows))


def load_schedule() -> list[dict[str, Any]]:
    path = settings.schedule_file
    if not path.is_file():
        raise FileNotFoundError(
            f"Файл расписания не найден: {path}. Поместите Excel в data/ или задайте SCHEDULE_FILE в .env."
        )
    stat = path.stat()
    return [dict(item) for item in _load_cached(str(path), stat.st_mtime_ns, stat.st_size)]


def get_schedule(
    query: str = "",
    teacher: str = "",
    group: str = "",
    day: str = "",
    parity: str = "all",
    subject: str = "",
    current_user: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    records = load_schedule()
    requested_teacher = teacher.strip() or (current_user.strip() if not group.strip() and not subject.strip() else "")
    if requested_teacher:
        records = [r for r in records if _matches(r["teacher"] + " " + r["section_teacher"], requested_teacher)]
    if group.strip():
        records = [r for r in records if _matches(r["group"], group)]
    if day.strip():
        records = [r for r in records if _matches(r["day"], day)]
    if subject.strip():
        records = [r for r in records if _matches(r["subject"], subject)]
    if parity and parity != "all":
        wanted = "нечётная" if parity in {"odd", "нечетная", "нечётная"} else "чётная"
        records = [r for r in records if r["parity"] in {wanted, "каждую неделю"}]
    if query.strip() and not (teacher.strip() or group.strip() or day.strip() or subject.strip() or parity != "all"):
        stop_words = {"что", "какие", "какой", "какая", "мое", "моя", "мой", "у", "меня", "мне", "есть", "будет", "расписание", "занятия", "занятий", "на", "в", "по", "для", "покажи", "найди"}
        terms = [t for t in _tokens(query) if len(t) > 2 and t not in stop_words]
        if terms:
            records = [r for r in records if any(
                term in _normal(" ".join(str(r.get(field, "")) for field in ("teacher", "section_teacher", "group", "day", "subject", "lesson_type", "room", "parity")))
                for term in terms
            )]
    records.sort(key=lambda r: (list(DAYS.values()).index(r["day"]) if r["day"] in DAYS.values() else 99,
                                int(r["pair"]) if str(r["pair"]).isdigit() else 99, r["time"], r["parity"]))
    total = len(records)
    records = records[:max(1, min(int(limit or 35), 100))]
    if not records:
        available_teachers = sorted({r["section_teacher"] for r in load_schedule() if r["section_teacher"]})
        return {
            "count": 0,
            "records": [],
            "available_teachers": available_teachers[:20],
            "note": "В исходном Excel представлены повторяющиеся недельные шаблоны по преподавателям; календарных дат и даты начала чётной/нечётной недели нет.",
        }
    return {
        "count": total,
        "returned": len(records),
        "records": records,
        "note": "В исходном Excel нет календарных дат и привязки номера недели к дате. Нечётность/чётность указана только в отдельных столбцах расписания. Не определяйте парность календарной недели по предположению.",
    }
