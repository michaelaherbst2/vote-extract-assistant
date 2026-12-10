
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import uuid

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "reports.db"

DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def initialize_database():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                reporting_unit TEXT NOT NULL,
                uploaded_by TEXT NOT NULL,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL,
                form_type TEXT,
                uploaded_at TEXT,
                status TEXT NOT NULL,
                extracted_text TEXT,
                assigned_to TEXT,
                verified_by TEXT,
                verified_at TEXT,
                notes TEXT
            )
        """)


def save_report(
    state,
    reporting_unit,
    uploaded_by,
    filename,
    file_bytes,
    form_type,
    extracted_text
):
    report_id = str(uuid.uuid4())
    filepath = UPLOAD_DIR / f"{report_id}.pdf"
    filepath.write_bytes(file_bytes)

    with connect() as conn:
        conn.execute("""
            INSERT INTO reports (
                id, state, reporting_unit,
                uploaded_by, filename, filepath,
                form_type, uploaded_at, status,
                extracted_text
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report_id,
            state,
            reporting_unit,
            uploaded_by,
            filename,
            str(filepath),
            form_type,
            timestamp(),
            "Needs verification",
            extracted_text
        ))

    return report_id


def get_reports():
    with connect() as conn:
        rows = conn.execute("""
            SELECT * FROM reports
            ORDER BY uploaded_at DESC
        """).fetchall()

    return [dict(row) for row in rows]


def get_report(report_id):
    with connect() as conn:
        row = conn.execute("""
            SELECT * FROM reports WHERE id = ?
        """, (report_id,)).fetchone()

    return dict(row) if row else None


def claim_report(report_id, operator):
    with connect() as conn:
        cursor = conn.execute("""
            UPDATE reports
            SET assigned_to = ?,
                status = 'In review'
            WHERE id = ?
              AND assigned_to IS NULL
              AND status = 'Needs verification'
        """, (operator, report_id))

        return cursor.rowcount == 1


def verify_report(report_id, operator, notes):
    with connect() as conn:
        cursor = conn.execute("""
            UPDATE reports
            SET status = 'Verified',
                verified_by = ?,
                verified_at = ?,
                notes = ?
            WHERE id = ?
              AND assigned_to = ?
              AND status = 'In review'
        """, (
            operator,
            timestamp(),
            notes,
            report_id,
            operator
        ))

        return cursor.rowcount == 1


def get_statistics():
    reports = get_reports()

    return {
        "total": len(reports),
        "pending": sum(
            r["status"] == "Needs verification"
            for r in reports
        ),
        "in_review": sum(
            r["status"] == "In review"
            for r in reports
        ),
        "verified": sum(
            r["status"] == "Verified"
            for r in reports
        )
    }
