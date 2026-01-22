import os
import re
import uuid
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from fastapi.responses import JSONResponse

import db

app = FastAPI(title="Local Gmail Batch Sender")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UPLOAD_ROOT = "uploads"
API_KEY = os.environ.get("LOCAL_MAIL_API_KEY", "changeme")

@app.on_event("startup")
def _startup():
    os.makedirs(UPLOAD_ROOT, exist_ok=True)
    db.init_db()

def _require_key(x_api_key: Optional[str]):
    # If you keep API_KEY as "changeme", it won’t enforce (not recommended).
    if API_KEY != "changeme" and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key.")

def _parse_recipients(raw: str) -> List[str]:
    parts = re.split(r"[,\n\r\t ]+", raw.strip())
    emails = [p.strip() for p in parts if p.strip()]

    bad = [e for e in emails if not EMAIL_RE.match(e)]
    if bad:
        raise HTTPException(status_code=400, detail=f"Invalid email(s): {bad[:5]}")

    seen, out = set(), []
    for e in emails:
        if e not in seen:
            out.append(e)
            seen.add(e)
    return out

@app.post("/send-batch")
async def send_batch(
    x_api_key: Optional[str] = Header(default=None),
    to: str = Form(...),
    subject: str = Form(...),
    text: str = Form(""),
    html: Optional[str] = Form(None),
    files: Optional[List[UploadFile]] = File(None),
):
    _require_key(x_api_key)

    recipients = _parse_recipients(to)
    if not recipients:
        raise HTTPException(status_code=400, detail="No recipients provided.")

    batch_folder = os.path.join(UPLOAD_ROOT, str(uuid.uuid4()))
    os.makedirs(batch_folder, exist_ok=True)

    attachment_paths: List[str] = []
    if files:
        for f in files:
            dest = os.path.join(batch_folder, f.filename)
            data = await f.read()
            with open(dest, "wb") as out:
                out.write(data)
            attachment_paths.append(dest)

    batch_id = db.enqueue_batch(recipients, subject, text, html, attachment_paths)
    return JSONResponse({"batch_id": batch_id, "queued": len(recipients)})

@app.get("/batches/{batch_id}")
def batch_status(batch_id: str, x_api_key: Optional[str] = Header(default=None)):
    _require_key(x_api_key)
    return db.get_batch_status(batch_id)