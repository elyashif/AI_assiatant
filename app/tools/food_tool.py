"""
יומן אוכל: הבוט רושם מה אכלת, וכל ערב ב-22:00 קיצור דרך באייפון מוסיף את היום
לסוף הפתק "יומן אוכל" באפליקציית Notes, עם כותרת בתחילת כל שבוע.
"""
from datetime import datetime, timedelta
from typing import Optional

from app.config import TIMEZONE
from app.db import get_connection

DAY_NAMES = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]  # לפי weekday()


def _parse_time(time: Optional[str]) -> datetime:
    """מקבל 'HH:MM' (היום) או 'YYYY-MM-DD HH:MM'. ברירת מחדל: עכשיו."""
    now = datetime.now(TIMEZONE)
    if not time:
        return now
    time = time.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%H:%M"):
        try:
            parsed = datetime.strptime(time, fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":
            parsed = now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
            return parsed
        return parsed.replace(tzinfo=TIMEZONE)
    return now


def log_food(items: str, estimated_calories: Optional[int] = None, time: Optional[str] = None) -> str:
    """
    רושם ביומן האוכל משהו שהמשתמש אכל או שתה.
    items: מה נאכל, בקצרה (למשל "חביתה, סלט, קפה").
    estimated_calories: הערכה גסה של הקלוריות בארוחה (לא חובה).
    time: מתי נאכל, 'HH:MM' להיום או 'YYYY-MM-DD HH:MM'. אם לא צוין - עכשיו.
    """
    items = (items or "").strip()
    if not items:
        return "לא צוין מה נאכל."
    eaten_at = _parse_time(time)
    try:
        with get_connection() as conn:
            row = conn.execute(
                "INSERT INTO food_log (eaten_at, items, estimated_calories) VALUES (%s, %s, %s) RETURNING id",
                (eaten_at, items, int(estimated_calories) if estimated_calories is not None else None),
            ).fetchone()
            conn.commit()
    except Exception as e:
        return f"שגיאה ברישום: {e}"
    return f"נרשם (מספר {row[0]}): {items} ({eaten_at.strftime('%H:%M')})"


def _entries(conn, where: str, params: list):
    rows = conn.execute(
        f"SELECT id, eaten_at, items, estimated_calories FROM food_log WHERE deleted = FALSE AND {where} ORDER BY eaten_at",
        params,
    ).fetchall()
    return [(i, at.astimezone(TIMEZONE), items, kcal) for i, at, items, kcal in rows]


def list_food(date: Optional[str] = None) -> dict:
    """
    מציג מה נאכל ביום מסוים, עם מספר כל רישום והערכת הקלוריות.
    date: תאריך בפורמט YYYY-MM-DD. אם לא צוין - היום.
    """
    try:
        day = datetime.strptime(date, "%Y-%m-%d").date() if date else datetime.now(TIMEZONE).date()
    except ValueError:
        return {"status": "error", "message": "Date must be YYYY-MM-DD."}
    start = datetime(day.year, day.month, day.day, tzinfo=TIMEZONE)
    try:
        with get_connection() as conn:
            entries = _entries(conn, "eaten_at >= %s AND eaten_at < %s", [start, start + timedelta(days=1)])
    except Exception as e:
        return {"status": "error", "message": str(e)}
    total = sum(kcal or 0 for *_, kcal in entries)
    return {
        "date": day.isoformat(),
        "entries": [{"id": i, "time": at.strftime("%H:%M"), "items": items, "estimated_calories": kcal}
                    for i, at, items, kcal in entries],
        "estimated_total_calories": total,
    }


def delete_food_entry(entry_id: int) -> str:
    """מוחק רישום מיומן האוכל לפי המספר שלו (מ-list_food)."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "UPDATE food_log SET deleted = TRUE WHERE id = %s AND deleted = FALSE RETURNING items, exported_at",
                (int(entry_id),),
            ).fetchone()
            conn.commit()
    except Exception as e:
        return f"שגיאה במחיקה: {e}"
    if not row:
        return f"לא נמצא רישום מספר {entry_id}."
    items, exported_at = row
    note = " הוא כבר נכנס לפתק באייפון, אז צריך למחוק אותו גם שם." if exported_at else ""
    return f"נמחק: {items}.{note}"


# ---------- ייצוא לפתק השבועי ----------

def week_start(day):
    """יום ראשון של השבוע (ראשון עד שבת) שהיום נמצא בו."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def week_span(day) -> str:
    """'20–26.12.2026' לשבוע שהיום נמצא בו."""
    sunday = week_start(day)
    saturday = sunday + timedelta(days=6)
    if sunday.month == saturday.month:
        return f"{sunday.day}–{saturday.day}.{saturday.month}.{saturday.year}"
    if sunday.year == saturday.year:
        return f"{sunday.day}.{sunday.month}–{saturday.day}.{saturday.month}.{saturday.year}"
    return f"{sunday.day}.{sunday.month}.{sunday.year}–{saturday.day}.{saturday.month}.{saturday.year}"


def week_title(day) -> str:
    return f"יומן אוכל | {week_span(day)}"


def week_header(day) -> str:
    return f"━━ שבוע {week_span(day)} ━━"


def day_section(day, entries) -> str:
    lines = [f"{DAY_NAMES[day.weekday()]} {day.day}.{day.month}"]
    for _, at, items, kcal in entries:
        lines.append(f"{at.strftime('%H:%M')} | {items} | {f'~{kcal}' if kcal is not None else '?'}")
    if any(kcal is not None for *_, kcal in entries):
        total = sum(kcal or 0 for *_, kcal in entries)
        lines.append(f"סה״כ משוער: ~{total:,} קק״ל")
    return "\n".join(lines)


def _week_already_exported(conn, day) -> bool:
    """האם כבר יוצא לפתק יום כלשהו מהשבוע הזה (ואז כותרת השבוע כבר קיימת בפתק)."""
    sunday = week_start(day)
    start = datetime(sunday.year, sunday.month, sunday.day, tzinfo=TIMEZONE)
    row = conn.execute(
        "SELECT 1 FROM food_log WHERE deleted = FALSE AND exported_at IS NOT NULL "
        "AND eaten_at >= %s AND eaten_at < %s LIMIT 1",
        (start, start + timedelta(days=7)),
    ).fetchone()
    return row is not None


def export_pending_days() -> list:
    """
    מחזיר את כל הימים שעוד לא יוצאו לאייפון, ומסמן אותם כמיוצאים.
    נקרא על ידי קיצור הדרך ב-22:00, שמוסיף כל יום לסוף הפתק הקבוע "יומן אוכל".
    ביום הראשון שמיוצא מכל שבוע, מתווספת לפניו כותרת שבוע.
    """
    now = datetime.now(TIMEZONE)
    with get_connection() as conn:
        entries = _entries(conn, "exported_at IS NULL AND eaten_at <= %s", [now])
        by_day = {}
        for entry in entries:
            by_day.setdefault(entry[1].date(), []).append(entry)
        # בודקים לפני הסימון, אילו שבועות כבר התחילו בפתק
        weeks_started = {week_start(day) for day in by_day if _week_already_exported(conn, day)}

        if entries:
            with conn.cursor() as cur:
                cur.executemany(
                    "UPDATE food_log SET exported_at = now() WHERE id = %s", [(i,) for i, *_ in entries]
                )
            conn.commit()

    days = []
    for day in sorted(by_day):
        section = day_section(day, by_day[day])
        if week_start(day) not in weeks_started:
            section = f"{week_header(day)}\n\n{section}"
            weeks_started.add(week_start(day))
        days.append({
            # להוספה לסוף הפתק "יומן אוכל" (שורה ריקה מפרידה בין ימים)
            "text": "\n" + section,
            "note_title": week_title(day),
            "new_note_text": f"{week_title(day)}\n\n{section}",
        })
    return days
