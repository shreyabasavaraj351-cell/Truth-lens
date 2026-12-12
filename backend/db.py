"""SQLite database helpers for users and reports/history."""
import datetime
import json
import os
import secrets
import sqlite3
from contextlib import closing


def resolve_db_path() -> str:
    raw = os.getenv("DATABASE_URL", "").strip()
    if raw.startswith("sqlite:///"):
        return raw[len("sqlite:///"):]
    return raw or "reports.db"


DB_PATH = resolve_db_path()


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def generate_public_id() -> str:
    return secrets.token_urlsafe(6).replace("-", "a").replace("_", "b")[:8]


def get_conn(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None):
    path = db_path or DB_PATH
    with closing(get_conn(path)) as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT,
                verdict TEXT,
                note TEXT,
                public_id TEXT UNIQUE,
                user_id INTEGER,
                check_type TEXT DEFAULT 'text',
                confidence INTEGER DEFAULT 0,
                fake_score REAL DEFAULT 0.5,
                reasons_json TEXT DEFAULT '[]',
                sources_json TEXT DEFAULT '[]',
                include_claim INTEGER DEFAULT 1,
                delete_token_hash TEXT,
                is_community INTEGER DEFAULT 0,
                created_at TEXT
            )
            """
        )
        # Migrate legacy reports table columns if upgrading an existing reports.db
        existing_cols = {row[1] for row in c.execute("PRAGMA table_info(reports)").fetchall()}
        migrations = {
            "public_id": "ALTER TABLE reports ADD COLUMN public_id TEXT",
            "user_id": "ALTER TABLE reports ADD COLUMN user_id INTEGER",
            "check_type": "ALTER TABLE reports ADD COLUMN check_type TEXT DEFAULT 'text'",
            "confidence": "ALTER TABLE reports ADD COLUMN confidence INTEGER DEFAULT 0",
            "fake_score": "ALTER TABLE reports ADD COLUMN fake_score REAL DEFAULT 0.5",
            "reasons_json": "ALTER TABLE reports ADD COLUMN reasons_json TEXT DEFAULT '[]'",
            "sources_json": "ALTER TABLE reports ADD COLUMN sources_json TEXT DEFAULT '[]'",
            "include_claim": "ALTER TABLE reports ADD COLUMN include_claim INTEGER DEFAULT 1",
            "delete_token_hash": "ALTER TABLE reports ADD COLUMN delete_token_hash TEXT",
            "is_community": "ALTER TABLE reports ADD COLUMN is_community INTEGER DEFAULT 0",
            "created_at": "ALTER TABLE reports ADD COLUMN created_at TEXT",
        }
        for col, sql in migrations.items():
            if col not in existing_cols:
                c.execute(sql)
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_reports_public_id ON reports(public_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_reports_user_id ON reports(user_id)")
        c.commit()


def create_user(name: str, email: str, password_hash: str, role: str = "user", db_path: str | None = None) -> dict:
    now = _utc_now()
    with closing(get_conn(db_path)) as c:
        cur = c.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at, is_active) VALUES (?,?,?,?,?,1)",
            (name, email, password_hash, role, now),
        )
        uid = cur.lastrowid
        c.commit()
        row = c.execute(
            "SELECT id, name, email, role, created_at, is_active FROM users WHERE id=?",
            (uid,),
        ).fetchone()
    return dict(row)


def get_user_by_email(email: str, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute(
            "SELECT id, name, email, role, created_at, is_active FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def get_user_auth_by_id(user_id: int, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None


def update_user_name(user_id: int, name: str, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        c.execute("UPDATE users SET name=? WHERE id=?", (name, user_id))
        c.commit()
    return get_user_by_id(user_id, db_path=db_path)


def update_user_password(user_id: int, password_hash: str, db_path: str | None = None):
    with closing(get_conn(db_path)) as c:
        c.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user_id))
        c.commit()


def delete_user_and_data(user_id: int, db_path: str | None = None):
    with closing(get_conn(db_path)) as c:
        c.execute("DELETE FROM reports WHERE user_id=?", (user_id,))
        c.execute("DELETE FROM users WHERE id=?", (user_id,))
        c.commit()


def save_report(
    *,
    content: str,
    verdict: str,
    note: str = "",
    user_id: int | None = None,
    check_type: str = "text",
    confidence: int = 0,
    fake_score: float = 0.5,
    reasons: list | None = None,
    sources: list | None = None,
    include_claim: bool = True,
    delete_token_hash: str | None = None,
    is_community: bool = False,
    db_path: str | None = None,
) -> dict:
    now = _utc_now()
    pub_id = generate_public_id()
    reasons_j = json.dumps(reasons or [], ensure_ascii=False)
    sources_j = json.dumps(sources or [], ensure_ascii=False)
    stored_content = (content or "")[:2000] if include_claim else ""

    with closing(get_conn(db_path)) as c:
        # Ensure unique public_id
        for _ in range(5):
            exists = c.execute("SELECT 1 FROM reports WHERE public_id=?", (pub_id,)).fetchone()
            if not exists:
                break
            pub_id = generate_public_id()

        cur = c.execute(
            """
            INSERT INTO reports (
                content, verdict, note, public_id, user_id, check_type,
                confidence, fake_score, reasons_json, sources_json,
                include_claim, delete_token_hash, is_community, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                stored_content,
                verdict,
                (note or "")[:500],
                pub_id,
                user_id,
                check_type,
                int(confidence),
                float(fake_score),
                reasons_j,
                sources_j,
                1 if include_claim else 0,
                delete_token_hash,
                1 if is_community else 0,
                now,
            ),
        )
        rid = cur.lastrowid
        c.commit()
    return {"id": rid, "public_id": pub_id, "created_at": now}


def get_report_by_public_id(public_id: str, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute("SELECT * FROM reports WHERE public_id=?", (public_id,)).fetchone()
        if not row and public_id.isdigit():
            row = c.execute("SELECT * FROM reports WHERE id=?", (int(public_id),)).fetchone()
    if not row:
        return None
    return _deserialize_report(row)


def get_share_by_public_id(public_id: str, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute(
            "SELECT * FROM reports WHERE public_id=?",
            (public_id,),
        ).fetchone()
    return _deserialize_report(row) if row else None


def delete_share_by_public_id(public_id: str, db_path: str | None = None) -> bool:
    with closing(get_conn(db_path)) as c:
        cur = c.execute("DELETE FROM reports WHERE public_id=?", (public_id,))
        c.commit()
        return cur.rowcount > 0


def _deserialize_report(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["reasons"] = json.loads(d.get("reasons_json") or "[]")
    except Exception:
        d["reasons"] = []
    try:
        d["sources"] = json.loads(d.get("sources_json") or "[]")
    except Exception:
        d["sources"] = []
    d["include_claim"] = bool(d.get("include_claim", 1))
    return d


def list_community_reports(limit: int = 50, db_path: str | None = None) -> list[dict]:
    with closing(get_conn(db_path)) as c:
        rows = c.execute(
            """
            SELECT id, content, verdict, note, public_id, created_at
            FROM reports
            WHERE is_community = 1 OR is_community IS NULL
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_user_history(user_id: int, page: int = 1, page_size: int = 20, db_path: str | None = None) -> dict:
    offset = max(0, (page - 1) * page_size)
    with closing(get_conn(db_path)) as c:
        total = c.execute("SELECT COUNT(*) FROM reports WHERE user_id=?", (user_id,)).fetchone()[0]
        rows = c.execute(
            "SELECT * FROM reports WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
            (user_id, page_size, offset),
        ).fetchall()
    return {
        "items": [_deserialize_report(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_user_history_item(user_id: int, item_id: int, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        row = c.execute(
            "SELECT * FROM reports WHERE id=? AND user_id=?",
            (item_id, user_id),
        ).fetchone()
    return _deserialize_report(row) if row else None


def delete_user_history_item(user_id: int, item_id: int, db_path: str | None = None) -> bool:
    with closing(get_conn(db_path)) as c:
        cur = c.execute("DELETE FROM reports WHERE id=? AND user_id=?", (item_id, user_id))
        c.commit()
        return cur.rowcount > 0


def clear_user_history(user_id: int, db_path: str | None = None) -> int:
    with closing(get_conn(db_path)) as c:
        cur = c.execute("DELETE FROM reports WHERE user_id=?", (user_id,))
        c.commit()
        return cur.rowcount


def list_all_users(db_path: str | None = None) -> list[dict]:
    with closing(get_conn(db_path)) as c:
        rows = c.execute(
            "SELECT id, name, email, role, created_at, is_active FROM users ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def set_user_active(user_id: int, is_active: bool, db_path: str | None = None) -> dict | None:
    with closing(get_conn(db_path)) as c:
        c.execute("UPDATE users SET is_active=? WHERE id=?", (1 if is_active else 0, user_id))
        c.commit()
    return get_user_by_id(user_id, db_path=db_path)


def get_admin_stats(db_path: str | None = None) -> dict:
    with closing(get_conn(db_path)) as c:
        users_count = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_users = c.execute("SELECT COUNT(*) FROM users WHERE is_active=1").fetchone()[0]
        reports_count = c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        verdict_rows = c.execute(
            "SELECT verdict, COUNT(*) as cnt FROM reports GROUP BY verdict"
        ).fetchall()
    return {
        "total_users": users_count,
        "active_users": active_users,
        "total_checks": reports_count,
        "verdict_counts": {r["verdict"] or "Unknown": r["cnt"] for r in verdict_rows},
    }
