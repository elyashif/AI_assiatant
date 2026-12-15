"""
פתקים: הבוט שומר פתקים במסד הנתונים, וקיצור דרך באייפון מעביר אותם
לאפליקציית Notes (כל פתק הופך לפתק נפרד).
"""
from typing import Optional

from app.config import TIMEZONE
from app.db import get_connection


def _make_title(text: str) -> str:
    first_line = text.strip().splitlines()[0] if text.strip() else "פתק"
    return first_line[:60]


def save_note(text: str, title: Optional[str] = None) -> str:
    """
    שומר פתק חדש. הפתק יועבר לאפליקציית Notes באייפון.
    text: תוכן הפתק, כמו שהמשתמש אמר אותו (אפשר כמה שורות).
    title: כותרת קצרה לפתק. אם לא צוינה, השורה הראשונה משמשת ככותרת.
    """
    text = (text or "").strip()
    if not text:
        return "הפתק ריק, לא נשמר."
    title = (title or "").strip() or _make_title(text)
    try:
        with get_connection() as conn:
            row = conn.execute(
                "INSERT INTO notes (title, body) VALUES (%s, %s) RETURNING id", (title, text)
            ).fetchone()
            conn.commit()
    except Exception as e:
        return f"שגיאה בשמירת הפתק: {e}"
    return f"הפתק נשמר (מספר {row[0]}): {title}. הוא יעבור לאפליקציית Notes באייפון בפעם הבאה שתפתח אותה."


def list_notes(query: Optional[str] = None, limit: int = 10) -> dict:
    """
    מציג פתקים שמורים, מהחדש לישן. אפשר לחפש לפי מילה.
    query: מילה או ביטוי לחיפוש בכותרת ובתוכן (לא חובה).
    limit: כמה פתקים להחזיר (עד 30).
    """
    limit = max(1, min(int(limit), 30))
    sql = "SELECT id, title, body, created_at, synced_at FROM notes WHERE deleted = FALSE"
    params = []
    if query:
        sql += " AND (title ILIKE %s OR body ILIKE %s)"
        params += [f"%{query}%", f"%{query}%"]
    sql += " ORDER BY id DESC LIMIT %s"
    params.append(limit)
    try:
        with get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as e:
        return {"status": "error", "message": str(e)}
    return {"count": len(rows), "notes": [
        {"id": note_id, "title": title, "text": body,
         "created": created_at.astimezone(TIMEZONE).strftime("%Y-%m-%d %H:%M"), "in_iphone_notes": synced_at is not None}
        for note_id, title, body, created_at, synced_at in rows
    ]}


def delete_note(note_id: int) -> str:
    """
    מוחק פתק מהבוט לפי המספר שלו (מ-list_notes).
    פתק שכבר הועבר לאייפון יישאר שם, ויש למחוק אותו ידנית באפליקציית Notes.
    """
    try:
        with get_connection() as conn:
            row = conn.execute(
                "UPDATE notes SET deleted = TRUE WHERE id = %s AND deleted = FALSE RETURNING title, synced_at",
                (int(note_id),),
            ).fetchone()
            conn.commit()
    except Exception as e:
        return f"שגיאה במחיקה: {e}"
    if not row:
        return f"לא נמצא פתק מספר {note_id}."
    title, synced_at = row
    note = " הוא כבר הועבר לאייפון, אז צריך למחוק אותו גם שם." if synced_at else ""
    return f"הפתק '{title}' נמחק.{note}"


def claim_pending_notes() -> list:
    """מחזיר את הפתקים שעוד לא הועברו לאייפון ומסמן אותם כמועברים. נקרא על ידי קיצור הדרך."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            UPDATE notes SET synced_at = now()
            WHERE synced_at IS NULL AND deleted = FALSE
            RETURNING id, title, body
            """
        ).fetchall()
        conn.commit()
    notes = []
    for _, title, body in sorted(rows):
        # Notes באייפון משתמש בשורה הראשונה ככותרת
        text = body if body.startswith(title) else f"{title}\n{body}"
        notes.append(text)
    return notes
