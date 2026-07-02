"""
Database layer for CodeHawk AI — stores review history and findings in SQLite.
Zero external dependencies, zero setup — just works.
"""

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config

DB_PATH = config.BASE_DIR / "codehawk.db"

_local = threading.local()


def _get_connection() -> sqlite3.Connection:
    """One connection per thread — SQLite requirement."""
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


@contextmanager
def _cursor():
    conn = _get_connection()
    cur = conn.cursor()
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db():
    """Create tables if they don't exist. Safe to call multiple times."""
    with _cursor() as cur:
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS reviews (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pr_url      TEXT    NOT NULL,
                pr_title    TEXT    DEFAULT '',
                owner       TEXT    DEFAULT '',
                repo        TEXT    DEFAULT '',
                pr_number   INTEGER DEFAULT 0,
                verdict     TEXT    DEFAULT '',
                files_reviewed INTEGER DEFAULT 0,
                files_skipped  INTEGER DEFAULT 0,
                status      TEXT    DEFAULT 'pending',
                error_message TEXT  DEFAULT '',
                summary_text  TEXT  DEFAULT '',
                risk_level    TEXT  DEFAULT 'LOW',
                created_at  TEXT    NOT NULL,
                completed_at TEXT   DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS findings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id   INTEGER NOT NULL,
                file_path   TEXT    NOT NULL,
                line        INTEGER DEFAULT 0,
                severity    TEXT    DEFAULT 'minor',
                category    TEXT    DEFAULT 'style',
                message     TEXT    DEFAULT '',
                suggestion  TEXT    DEFAULT '',
                FOREIGN KEY (review_id) REFERENCES reviews(id) ON DELETE CASCADE
            );
        """)


# ---------------------------------------------------------------------------
# Review CRUD
# ---------------------------------------------------------------------------

def create_review(pr_url: str, owner: str, repo: str, pr_number: int) -> int:
    """Insert a new pending review and return its ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO reviews (pr_url, owner, repo, pr_number, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
            (pr_url, owner, repo, pr_number, now),
        )
        return cur.lastrowid


def update_review_status(review_id: int, status: str, error_message: str = ""):
    with _cursor() as cur:
        cur.execute(
            "UPDATE reviews SET status = ?, error_message = ? WHERE id = ?",
            (status, error_message, review_id),
        )


def complete_review(review_id: int, pr_title: str, verdict: str, files_reviewed: int, files_skipped: int, summary_text: str = "", risk_level: str = "LOW"):
    now = datetime.now(timezone.utc).isoformat()
    with _cursor() as cur:
        # Check if columns exist (for migration compatibility)
        try:
            cur.execute(
                "UPDATE reviews SET status = 'completed', pr_title = ?, verdict = ?, files_reviewed = ?, files_skipped = ?, summary_text = ?, risk_level = ?, completed_at = ? WHERE id = ?",
                (pr_title, verdict, files_reviewed, files_skipped, summary_text, risk_level, now, review_id),
            )
        except sqlite3.OperationalError:
            cur.execute(
                "UPDATE reviews SET status = 'completed', pr_title = ?, verdict = ?, files_reviewed = ?, files_skipped = ?, completed_at = ? WHERE id = ?",
                (pr_title, verdict, files_reviewed, files_skipped, now, review_id),
            )


def add_finding(review_id: int, file_path: str, line: int, severity: str, category: str, message: str, suggestion: str = ""):
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO findings (review_id, file_path, line, severity, category, message, suggestion) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (review_id, file_path, line, severity, category, message, suggestion),
        )


def get_review(review_id: int) -> dict | None:
    with _cursor() as cur:
        cur.execute("SELECT * FROM reviews WHERE id = ?", (review_id,))
        row = cur.fetchone()
        if not row:
            return None
        review = dict(row)
        cur.execute("SELECT * FROM findings WHERE review_id = ? ORDER BY severity, file_path, line", (review_id,))
        review["findings"] = [dict(f) for f in cur.fetchall()]
        return review


def get_reviews(limit: int = 50) -> list[dict]:
    with _cursor() as cur:
        cur.execute("SELECT * FROM reviews ORDER BY created_at DESC LIMIT ?", (limit,))
        reviews = []
        for row in cur.fetchall():
            r = dict(row)
            cur.execute("SELECT COUNT(*) as cnt FROM findings WHERE review_id = ?", (r["id"],))
            r["findings_count"] = cur.fetchone()["cnt"]
            reviews.append(r)
        return reviews


def delete_review(review_id: int) -> bool:
    with _cursor() as cur:
        cur.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        return cur.rowcount > 0


def get_stats() -> dict:
    with _cursor() as cur:
        cur.execute("SELECT COUNT(*) as total FROM reviews WHERE status = 'completed'")
        total = cur.fetchone()["total"]

        cur.execute("SELECT COUNT(*) as cnt FROM findings")
        total_findings = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) as cnt FROM findings WHERE severity = 'critical'")
        critical = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) as cnt FROM reviews WHERE status = 'completed' AND verdict = 'APPROVE'")
        approved = cur.fetchone()["cnt"]

        approval_rate = round(approved / total * 100) if total > 0 else 0

        cur.execute("""
            SELECT severity, COUNT(*) as cnt FROM findings
            GROUP BY severity ORDER BY cnt DESC
        """)
        by_severity = {row["severity"]: row["cnt"] for row in cur.fetchall()}

        cur.execute("""
            SELECT category, COUNT(*) as cnt FROM findings
            GROUP BY category ORDER BY cnt DESC
        """)
        by_category = {row["category"]: row["cnt"] for row in cur.fetchall()}

        return {
            "total_reviews": total,
            "total_findings": total_findings,
            "critical_count": critical,
            "approval_rate": approval_rate,
            "by_severity": by_severity,
            "by_category": by_category,
        }


# Auto-init on import
init_db()
