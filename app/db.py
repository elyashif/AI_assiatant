"""
חיבור למסד הנתונים (Postgres ב-Neon). הכתובת נלקחת מ-DATABASE_URL.
הטבלאות נוצרות אוטומטית בפעם הראשונה.
"""
from contextlib import contextmanager

from app.config import DATABASE_URL

_initialized = False

TABLES = [
    """
    CREATE TABLE IF NOT EXISTS shopping_items (
        id          SERIAL PRIMARY KEY,
        item        TEXT NOT NULL,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        synced_at   TIMESTAMPTZ
    )
    """,
    # היסטוריית השיחה של כל צ'אט, כדי שהבוט לא ישכח כשהשרת עולה מחדש
    """
    CREATE TABLE IF NOT EXISTS chat_history (
        session_id  TEXT PRIMARY KEY,
        contents    JSONB NOT NULL,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    # פרטי אימוני Arbox שנמשכו, כדי לדעת מה להכניס ליומן אחרי ההרשמה מהאייפון
    """
    CREATE TABLE IF NOT EXISTS arbox_classes (
        schedule_id TEXT PRIMARY KEY,
        details     JSONB NOT NULL,
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    # פתקים, שמועברים לאפליקציית Notes באייפון
    """
    CREATE TABLE IF NOT EXISTS notes (
        id          SERIAL PRIMARY KEY,
        title       TEXT NOT NULL,
        body        TEXT NOT NULL,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        synced_at   TIMESTAMPTZ,
        deleted     BOOLEAN NOT NULL DEFAULT FALSE
    )
    """,
    # יומן אוכל, שמיוצא כל ערב לפתק שבועי באייפון
    """
    CREATE TABLE IF NOT EXISTS food_log (
        id                  SERIAL PRIMARY KEY,
        eaten_at            TIMESTAMPTZ NOT NULL,
        items               TEXT NOT NULL,
        estimated_calories  INTEGER,
        created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
        exported_at         TIMESTAMPTZ,
        deleted             BOOLEAN NOT NULL DEFAULT FALSE
    )
    """,
    # יומן הפעולות שהבוט ביצע בפועל
    """
    CREATE TABLE IF NOT EXISTS bot_actions (
        id          SERIAL PRIMARY KEY,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        tool        TEXT NOT NULL,
        args        JSONB,
        result      TEXT,
        session_id  TEXT
    )
    """,
]


def is_configured() -> bool:
    return bool(DATABASE_URL)


@contextmanager
def get_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set")
    import psycopg  # מיובא כאן כדי שהבוט יעלה גם בלי מסד נתונים

    with psycopg.connect(DATABASE_URL, connect_timeout=10) as conn:
        _ensure_tables(conn)
        yield conn


def _ensure_tables(conn):
    global _initialized
    if _initialized:
        return
    for statement in TABLES:
        conn.execute(statement)
    conn.commit()
    _initialized = True
