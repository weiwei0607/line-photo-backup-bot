"""
Shared notebook — LINE Keep replacement using Google Sheets.
"""

import os
import base64
import json
import re
from datetime import datetime, timezone, timedelta

_TW_TZ = timezone(timedelta(hours=8))
_SHEETS_SERVICE = None
_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "").strip()
_TAB = "記事本"


def _get_service():
    global _SHEETS_SERVICE
    if _SHEETS_SERVICE is not None:
        return _SHEETS_SERVICE
    b64 = os.environ.get("GOOGLE_DRIVE_CREDENTIALS_BASE64", "")
    if not b64 or not _SHEET_ID:
        return None
    try:
        info = json.loads(base64.b64decode(b64).decode("utf-8"))
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        _SHEETS_SERVICE = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return _SHEETS_SERVICE
    except Exception as e:
        print(f"[Note] Sheets init failed: {e}")
        return None


def _today():
    return datetime.now(_TW_TZ).strftime("%Y-%m-%d")


def _now():
    return datetime.now(_TW_TZ).strftime("%H:%M")


def _ensure_header():
    svc = _get_service()
    if not svc:
        return
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range=f"{_TAB}!A1"
        ).execute()
        if result.get("values"):
            return
        svc.spreadsheets().values().append(
            spreadsheetId=_SHEET_ID,
            range=f"{_TAB}!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [["日期", "時間", "成員", "標題", "內容", "標籤"]]},
        ).execute()
    except Exception:
        pass


def _read_all():
    svc = _get_service()
    if not svc:
        return []
    _ensure_header()
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range=f"{_TAB}!A2:F1000"
        ).execute()
        return result.get("values", [])
    except Exception:
        return []


def _append_row(row):
    svc = _get_service()
    if not svc:
        return False
    _ensure_header()
    try:
        svc.spreadsheets().values().append(
            spreadsheetId=_SHEET_ID,
            range=f"{_TAB}!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [row]},
        ).execute()
        return True
    except Exception as e:
        print(f"[Note] Append failed: {e}")
        return False


def add_note(member: str, title: str, content: str, tags: str = "") -> bool:
    return _append_row([_today(), _now(), member, title, content, tags])


def list_notes(limit: int = 10) -> list[dict]:
    rows = _read_all()
    notes = []
    for r in reversed(rows):  # 最新的在前面
        if len(r) >= 4:
            notes.append({
                "date": r[0] if len(r) > 0 else "",
                "time": r[1] if len(r) > 1 else "",
                "member": r[2] if len(r) > 2 else "",
                "title": r[3] if len(r) > 3 else "",
                "content": r[4] if len(r) > 4 else "",
                "tags": r[5] if len(r) > 5 else "",
            })
        if len(notes) >= limit:
            break
    return notes


def search_notes(keyword: str) -> list[dict]:
    rows = _read_all()
    results = []
    kw = keyword.lower()
    for r in reversed(rows):
        if len(r) >= 4:
            title = r[3] if len(r) > 3 else ""
            content = r[4] if len(r) > 4 else ""
            if kw in title.lower() or kw in content.lower():
                results.append({
                    "date": r[0] if len(r) > 0 else "",
                    "time": r[1] if len(r) > 1 else "",
                    "member": r[2] if len(r) > 2 else "",
                    "title": title,
                    "content": content,
                    "tags": r[5] if len(r) > 5 else "",
                })
    return results


def delete_note(title: str) -> bool:
    svc = _get_service()
    if not svc:
        return False
    rows = _read_all()
    for i, r in enumerate(rows, start=2):  # row 2 = first data row
        if len(r) > 3 and r[3] == title:
            try:
                svc.spreadsheets().batchUpdate(
                    spreadsheetId=_SHEET_ID,
                    body={"requests": [{"deleteDimension": {
                        "range": {"sheetId": _get_sheet_id(), "dimension": "ROWS", "startIndex": i - 1, "endIndex": i}
                    }}]},
                ).execute()
                return True
            except Exception as e:
                print(f"[Note] Delete failed: {e}")
                return False
    return False


def _get_sheet_id():
    svc = _get_service()
    if not svc:
        return None
    meta = svc.spreadsheets().get(spreadsheetId=_SHEET_ID).execute()
    for s in meta.get("sheets", []):
        if s["properties"]["title"] == _TAB:
            return s["properties"]["sheetId"]
    return None


def is_configured() -> bool:
    return bool(_SHEET_ID and os.environ.get("GOOGLE_DRIVE_CREDENTIALS_BASE64", ""))
