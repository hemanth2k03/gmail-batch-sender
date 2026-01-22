import base64
import mimetypes
import os
from email.message import EmailMessage
from typing import List, Optional

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

MAX_TOTAL_ATTACH_BYTES = 18 * 1024 * 1024  # safe cap

def _load_service():
    if not os.path.exists("token.json"):
        raise FileNotFoundError("Missing token.json. Run: python auth.py")

    creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    return build("gmail", "v1", credentials=creds)

def _guess_mime(path: str) -> str:
    mt, _ = mimetypes.guess_type(path)
    return mt or "application/octet-stream"

def _build_raw(to_addr: str, subject: str, text: str, html: Optional[str], attachment_paths: List[str]) -> str:
    msg = EmailMessage()
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(text or "")

    if html:
        msg.add_alternative(html, subtype="html")

    total = 0
    for p in attachment_paths:
        size = os.path.getsize(p)
        total += size
        if total > MAX_TOTAL_ATTACH_BYTES:
            raise ValueError("Attachments too large for safe sending. Reduce size or send links.")

        with open(p, "rb") as f:
            data = f.read()

        maintype, subtype = _guess_mime(p).split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=os.path.basename(p))

    raw_bytes = msg.as_bytes()
    return base64.urlsafe_b64encode(raw_bytes).decode("utf-8")

def send_one(to_addr: str, subject: str, text: str, html: Optional[str], attachment_paths: List[str]) -> str:
    service = _load_service()
    raw = _build_raw(to_addr, subject, text, html, attachment_paths)
    resp = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return resp.get("id", "")