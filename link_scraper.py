"""
Link scraper + summarizer — extracts URLs, fetches titles, saves to Sheets.
Uses requests (no heavy deps). Falls back to meta extraction.
"""

import os
import re
import base64
import json
from datetime import datetime, timezone, timedelta
import requests

_TW_TZ = timezone(timedelta(hours=8))
_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "").strip()
_TAB = "連結庫"
_SHEETS_SERVICE = None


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
        print(f"[Link] Sheets init failed: {e}")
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
            body={"values": [["日期", "時間", "成員", "標題", "URL", "摘要"]]},
        ).execute()
    except Exception:
        pass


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
        print(f"[Link] Append failed: {e}")
        return False


def extract_urls(text: str) -> list[str]:
    """Extract http/https URLs from text."""
    pattern = r'https?://[^\s\u3000<>"{}|\\^`\[\]]+'
    found = re.findall(pattern, text)
    return list(dict.fromkeys(found))  # dedupe preserve order


def fetch_title(url: str, timeout: int = 8) -> tuple[str, str]:
    """Fetch page title + first paragraph text. Returns (title, snippet)."""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }
        r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        r.raise_for_status()
        html = r.text

        # Title
        title = url
        m = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        if m:
            import html as _html
            title = _html.unescape(m.group(1)).strip().replace("\n", " ").replace("\r", "")
            if len(title) > 200:
                title = title[:200]

        # Meta description
        snippet = ""
        md = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)', html, re.IGNORECASE)
        if not md:
            md = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']', html, re.IGNORECASE)
        if md:
            snippet = md.group(1).strip()
        else:
            # First <p> text
            mp = re.search(r'<p[^>]*>(.*?)</p>', html, re.IGNORECASE | re.DOTALL)
            if mp:
                import html as _html
                snippet = re.sub(r'<[^>]+>', '', mp.group(1))
                snippet = _html.unescape(snippet).strip().replace("\n", " ")
                snippet = snippet[:200]

        return title, snippet
    except Exception as e:
        print(f"[Link] Fetch failed for {url}: {e}")
        return url, ""


def save_link(member: str, url: str, title: str = "", snippet: str = "") -> bool:
    if not title:
        title, snippet = fetch_title(url)
    return _append_row([_today(), _now(), member, title, url, snippet])


def list_links(limit: int = 10) -> list[dict]:
    svc = _get_service()
    if not svc:
        return []
    _ensure_header()
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range=f"{_TAB}!A2:F1000"
        ).execute()
        rows = result.get("values", [])
        links = []
        for r in reversed(rows):
            if len(r) >= 5:
                links.append({
                    "date": r[0] if len(r) > 0 else "",
                    "time": r[1] if len(r) > 1 else "",
                    "member": r[2] if len(r) > 2 else "",
                    "title": r[3] if len(r) > 3 else "",
                    "url": r[4] if len(r) > 4 else "",
                    "snippet": r[5] if len(r) > 5 else "",
                })
            if len(links) >= limit:
                break
        return links
    except Exception:
        return []


def search_links(keyword: str) -> list[dict]:
    svc = _get_service()
    if not svc:
        return []
    _ensure_header()
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=_SHEET_ID, range=f"{_TAB}!A2:F1000"
        ).execute()
        rows = result.get("values", [])
        kw = keyword.lower()
        results = []
        for r in reversed(rows):
            if len(r) >= 5:
                title = r[3] if len(r) > 3 else ""
                url = r[4] if len(r) > 4 else ""
                snippet = r[5] if len(r) > 5 else ""
                if kw in title.lower() or kw in url.lower() or kw in snippet.lower():
                    results.append({
                        "date": r[0] if len(r) > 0 else "",
                        "time": r[1] if len(r) > 1 else "",
                        "member": r[2] if len(r) > 2 else "",
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                    })
        return results
    except Exception:
        return []


def is_configured() -> bool:
    return bool(_SHEET_ID and os.environ.get("GOOGLE_DRIVE_CREDENTIALS_BASE64", ""))
