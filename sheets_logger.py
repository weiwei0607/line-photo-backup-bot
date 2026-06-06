"""
Optional Google Sheets logger for backup records.
Uses the same Service Account credentials as Drive.
"""

import os
import base64
import json
from datetime import datetime, timezone, timedelta

_TW_TZ = timezone(timedelta(hours=8))
_SHEETS_SERVICE = None
_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "").strip()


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
        print(f"[Sheets] Init failed: {e}")
        return None


def _today():
    return datetime.now(_TW_TZ).strftime("%Y-%m-%d")


def _now():
    return datetime.now(_TW_TZ).strftime("%H:%M:%S")


def ensure_header():
    svc = _get_service()
    if not svc:
        return
    try:
        # Check if A1 has header
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range="圖片備份!A1"
        ).execute()
        if result.get("values"):
            return
        # Write header
        svc.spreadsheets().values().append(
            spreadsheetId=_SHEET_ID,
            range="圖片備份!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [["日期", "時間", "成員", "檔名", "Drive ID", "連結", "大小(bytes)"]]},
        ).execute()
    except Exception:
        pass


def log_backup(member: str, filename: str, drive_id: str, link: str, size: int):
    svc = _get_service()
    if not svc:
        return
    ensure_header()
    try:
        svc.spreadsheets().values().append(
            spreadsheetId=_SHEET_ID,
            range="圖片備份!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [[_today(), _now(), member, filename, drive_id, link, size]]},
        ).execute()
    except Exception as e:
        print(f"[Sheets] Log failed: {e}")


def get_summary() -> str:
    svc = _get_service()
    if not svc:
        return "📸 圖片備份助手運作中（Sheets 未設定，無法顯示統計）"
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range="圖片備份!A2:H1000"
        ).execute()
        rows = result.get("values", [])
        today = _today()
        today_rows = [r for r in rows if r and r[0] == today]
        count = len(today_rows)
        total = sum(int(r[6]) for r in today_rows if len(r) > 6 and r[6])
        mb = round(total / 1024 / 1024, 2)
        return f"📸 今日已備份 {count} 張照片（{mb} MB）"
    except Exception:
        return "📸 今日還沒有備份照片"
