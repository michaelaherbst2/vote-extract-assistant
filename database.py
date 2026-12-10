import sqlite3
import hashlib
import uuid
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / 'data'
UPLOAD_DIR = DATA_DIR / 'uploads'
DB_PATH = DATA_DIR / 'reports.db'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn

def timestamp():
    return datetime.now(timezone.utc).isoformat()

def initialize_database():
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('''CREATE TABLE IF NOT EXISTS reports (
            id TEXT PRIMARY KEY, state TEXT NOT NULL, reporting_unit TEXT NOT NULL,
            uploaded_by TEXT NOT NULL, filename TEXT NOT NULL, filepath TEXT NOT NULL,
            form_type TEXT, uploaded_at TEXT, status TEXT NOT NULL, extracted_text TEXT,
            assigned_to TEXT, verified_by TEXT, verified_at TEXT, notes TEXT,
            source_hash TEXT)''')
        if 'source_hash' not in [r[1] for r in conn.execute('PRAGMA table_info(reports)')]:
            conn.execute('ALTER TABLE reports ADD COLUMN source_hash TEXT')
        for row in conn.execute('SELECT id, filepath FROM reports WHERE source_hash IS NULL').fetchall():
            path = Path(row['filepath'])
            if path.is_file():
                conn.execute('UPDATE reports SET source_hash=? WHERE id=?', (hashlib.sha256(path.read_bytes()).hexdigest(), row['id']))

def find_duplicate(state, reporting_unit, source_hash):
    with connect() as conn:
        row = conn.execute('SELECT id FROM reports WHERE state=? AND reporting_unit=? AND source_hash=? ORDER BY uploaded_at LIMIT 1', (state, reporting_unit, source_hash)).fetchone()
        return row['id'] if row else None

def save_report(state, reporting_unit, uploaded_by, filename, file_bytes, form_type, extracted_text, source_hash=None):
    digest = source_hash or hashlib.sha256(file_bytes).hexdigest()
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT id FROM reports WHERE state=? AND reporting_unit=? AND source_hash=? ORDER BY uploaded_at LIMIT 1', (state, reporting_unit, digest)).fetchone()
        if row:
            return row['id'], False
        rid = str(uuid.uuid4())
        path = UPLOAD_DIR / f'{rid}.pdf'
        try:
            path.write_bytes(file_bytes)
            conn.execute('''INSERT INTO reports (id,state,reporting_unit,uploaded_by,filename,filepath,form_type,uploaded_at,status,extracted_text,source_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)''', (rid,state,reporting_unit,uploaded_by,filename,str(path),form_type,timestamp(),'Needs verification',extracted_text,digest))
            conn.commit()
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return rid, True

def get_reports():
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM reports ORDER BY uploaded_at DESC')]

def get_report(report_id):
    with connect() as conn:
        row = conn.execute('SELECT * FROM reports WHERE id=?',(report_id,)).fetchone()
        return dict(row) if row else None

def claim_report(report_id, operator):
    with connect() as conn:
        return conn.execute("UPDATE reports SET assigned_to=?, status='In review' WHERE id=? AND assigned_to IS NULL AND status='Needs verification'",(operator,report_id)).rowcount == 1

def verify_report(report_id, operator, notes):
    with connect() as conn:
        return conn.execute("UPDATE reports SET status='Verified', verified_by=?, verified_at=?, notes=? WHERE id=? AND assigned_to=? AND status='In review'",(operator,timestamp(),notes,report_id,operator)).rowcount == 1

def get_statistics():
    reports = get_reports()
    return dict(total=len(reports), pending=sum(r['status']=='Needs verification' for r in reports), in_review=sum(r['status']=='In review' for r in reports), verified=sum(r['status']=='Verified' for r in reports))


def reopen_report(report_id, operator):
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT * FROM reports WHERE id=? AND status='Verified'", (report_id,)).fetchone()
        if not row:
            return False
        conn.execute('CREATE TABLE IF NOT EXISTS report_events (report_id TEXT, action TEXT, actor TEXT, occurred_at TEXT, previous_status TEXT, previous_verified_by TEXT, previous_verified_at TEXT, previous_notes TEXT)')
        conn.execute('INSERT INTO report_events VALUES (?,?,?,?,?,?,?,?)', (report_id,'Reopened',operator,timestamp(),row['status'],row['verified_by'],row['verified_at'],row['notes']))
        return conn.execute("UPDATE reports SET status='Needs verification', assigned_to=NULL, verified_by=NULL, verified_at=NULL, notes=NULL WHERE id=?", (report_id,)).rowcount == 1

def archive_report(report_id, operator):
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT * FROM reports WHERE id=? AND status='Needs verification'", (report_id,)).fetchone()
        if not row:
            return False
        conn.execute('CREATE TABLE IF NOT EXISTS report_events (report_id TEXT, action TEXT, actor TEXT, occurred_at TEXT, previous_status TEXT, previous_verified_by TEXT, previous_verified_at TEXT, previous_notes TEXT)')
        conn.execute('INSERT INTO report_events VALUES (?,?,?,?,?,?,?,?)', (report_id,'Archived',operator,timestamp(),row['status'],row['verified_by'],row['verified_at'],row['notes']))
        return conn.execute("UPDATE reports SET status='Archived' WHERE id=?", (report_id,)).rowcount == 1
