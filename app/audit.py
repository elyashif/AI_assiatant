"""
יומן פעולות: כל פעולה שהבוט מבצע בעולם (אירוע ביומן, מייל, רשימת קניות) נרשמת כאן,
כדי שתמיד אפשר יהיה לבדוק מה הוא עשה בפועל, ומתי.
"""
import json
from datetime import datetime
from typing import Optional

from app import db
from app.config import TIMEZONE

# כלים שמשנים משהו בעולם. כלים שרק קוראים מידע לא נרשמים.
ACTION_TOOLS = {"create_calendar_event", "send_email", "add_to_shopping_list", "book_crossfit_class",
                "save_note", "delete_note", "log_food", "delete_food_entry"}

_local_log = []


def record_action(tool: str, args: dict, result, session_id: Optional[str] = None):
    if tool not in ACTION_TOOLS:
        return
    result_text = json.dumps(result, ensure_ascii=False, default=str)[:500]
    entry = {
        "time": datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M"),
        "tool": tool,
        "args": args,
        "result": result_text,
        "session_id": session_id,
    }
    _local_log.append(entry)
    del _local_log[:-50]
    if not db.is_configured():
        return
    from psycopg.types.json import Jsonb
    try:
        with db.get_connection() as conn:
            conn.execute(
                "INSERT INTO bot_actions (tool, args, result, session_id) VALUES (%s, %s, %s, %s)",
                (tool, Jsonb(args), result_text, session_id),
            )
            conn.commit()
    except Exception as e:
        print(f"[audit] could not record action: {e}")


def get_recent_bot_actions(limit: int = 10) -> dict:
    """
    מחזיר את הפעולות האחרונות שהבוט ביצע בפועל (אירועים ביומן, מיילים, פריטים לקניות, הרשמות),
    עם הזמן שבו בוצעו. משמש כדי לענות בדיוק על "מה עשית?" / "מה הכנסת ליומן?".
    limit: כמה פעולות להחזיר (עד 30).
    """
    limit = max(1, min(int(limit), 30))
    if not db.is_configured():
        return {"actions": list(reversed(_local_log[-limit:])),
                "note": "Only actions since the last server restart are available."}
    try:
        with db.get_connection() as conn:
            rows = conn.execute(
                "SELECT created_at, tool, args, result FROM bot_actions ORDER BY id DESC LIMIT %s", (limit,)
            ).fetchall()
    except Exception as e:
        return {"status": "error", "message": str(e)}
    return {"actions": [
        {"time": created_at.astimezone(TIMEZONE).strftime("%Y-%m-%d %H:%M"), "tool": tool, "args": args, "result": result}
        for created_at, tool, args, result in rows
    ]}
