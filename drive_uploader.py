"""
Google Drive uploader — Service Account via base64 env var.
No credentials in code.
"""

import os
import json
import base64
import io
from datetime import datetime, timezone, timedelta

_TW_TZ = timezone(timedelta(hours=8))
_DRIVE_SERVICE = None


def _get_service():
    global _DRIVE_SERVICE
    if _DRIVE_SERVICE is not None:
        return _DRIVE_SERVICE

    b64 = os.environ.get("GOOGLE_DRIVE_CREDENTIALS_BASE64", "")
    if not b64:
        return None

    try:
        info = json.loads(base64.b64decode(b64).decode("utf-8"))
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/drive.file"]
        )
        _DRIVE_SERVICE = build("drive", "v3", credentials=creds, cache_discovery=False)
        return _DRIVE_SERVICE
    except Exception as e:
        print(f"[Drive] Init failed: {e}")
        return None


def upload(filename: str, content: bytes, mime: str = "image/jpeg") -> dict | None:
    service = _get_service()
    if not service:
        return None

    folder = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    meta = {"name": filename}
    if folder:
        meta["parents"] = [folder]

    try:
        from googleapiclient.http import MediaIoBaseUpload

        media = MediaIoBaseUpload(io.BytesIO(content), mimetype=mime, resumable=True)
        file = service.files().create(body=meta, media_body=media, fields="id,name,webViewLink").execute()

        # Make file viewable by anyone with link
        service.permissions().create(
            fileId=file["id"], body={"type": "anyone", "role": "reader"}, fields="id"
        ).execute()

        print(f"[Drive] Uploaded: {file.get('webViewLink')}")
        return file
    except Exception as e:
        print(f"[Drive] Upload failed: {e}")
        return None


def is_configured() -> bool:
    return bool(os.environ.get("GOOGLE_DRIVE_CREDENTIALS_BASE64", ""))
