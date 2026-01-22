import json
import sqlite3
import time
import uuid

DB_PATH = "mailqueue.db"

def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with conn() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS email_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            to_addr TEXT NOT NULL,
            subject TEXT NOT NULL,
            text_body TEXT NOT NULL,
            html_body TEXT,
            attachments_json TEXT NOT NULL,
            status TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            next_run_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            sent_at INTEGER,
            last_error TEXT
        )
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status_next ON email_jobs(status, next_run_at)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_jobs_batch ON email_jobs(batch_id)")

def enqueue_batch(to_list, subject, text, html, attachment_paths):
    batch_id = str(uuid.uuid4())
    now = int(time.time())
    payload = json.dumps(attachment_paths)

    with conn() as con:
        for to_addr in to_list:
            con.execute(
                """INSERT INTO email_jobs
                   (batch_id, to_addr, subject, text_body, html_body, attachments_json,
                    status, attempt_count, next_run_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, 'PENDING', 0, ?, ?)""",
                (batch_id, to_addr, subject, text, html, payload, now, now),
            )
    return batch_id

def fetch_next_job():
    now = int(time.time())
    with conn() as con:
        row = con.execute(
            """SELECT * FROM email_jobs
               WHERE status='PENDING' AND next_run_at <= ?
               ORDER BY created_at ASC
               LIMIT 1""",
            (now,),
        ).fetchone()
        return dict(row) if row else None

def mark_sending(job_id):
    with conn() as con:
        con.execute("UPDATE email_jobs SET status='SENDING' WHERE id=?", (job_id,))

def mark_sent(job_id):
    now = int(time.time())
    with conn() as con:
        con.execute(
            "UPDATE email_jobs SET status='SENT', sent_at=?, last_error=NULL WHERE id=?",
            (now, job_id),
        )

def mark_failed(job_id, err, retry_seconds):
    now = int(time.time())
    with conn() as con:
        row = con.execute("SELECT attempt_count FROM email_jobs WHERE id=?", (job_id,)).fetchone()
        attempts = (row["attempt_count"] if row else 0) + 1

        if attempts >= 5:
            con.execute(
                "UPDATE email_jobs SET status='FAILED', attempt_count=?, last_error=? WHERE id=?",
                (attempts, err, job_id),
            )
        else:
            con.execute(
                """UPDATE email_jobs
                   SET status='PENDING', attempt_count=?, last_error=?, next_run_at=?
                   WHERE id=?""",
                (attempts, err, now + retry_seconds, job_id),
            )

def jobs_in_last_24h_sent_count():
    now = int(time.time())
    day_ago = now - 86400
    with conn() as con:
        row = con.execute(
            "SELECT COUNT(*) AS c FROM email_jobs WHERE status='SENT' AND sent_at >= ?",
            (day_ago,),
        ).fetchone()
        return int(row["c"])

def oldest_sent_in_last_24h():
    now = int(time.time())
    day_ago = now - 86400
    with conn() as con:
        row = con.execute(
            "SELECT MIN(sent_at) AS m FROM email_jobs WHERE status='SENT' AND sent_at >= ?",
            (day_ago,),
        ).fetchone()
        return int(row["m"]) if row and row["m"] is not None else None

def get_batch_status(batch_id):
    with conn() as con:
        rows = con.execute(
            """SELECT status, COUNT(*) AS c
               FROM email_jobs
               WHERE batch_id=?
               GROUP BY status""",
            (batch_id,),
        ).fetchall()

        out = {"PENDING": 0, "SENDING": 0, "SENT": 0, "FAILED": 0}
        for r in rows:
            out[r["status"]] = int(r["c"])
        return out