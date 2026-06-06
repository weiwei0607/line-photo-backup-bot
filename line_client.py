"""
LINE Content API client — download images from LINE.
"""

import requests
from config import LINE_CHANNEL_ACCESS_TOKEN


def download_image(message_id: str) -> bytes | None:
    """Download image binary from LINE Content API."""
    if not LINE_CHANNEL_ACCESS_TOKEN:
        return None
    url = f"https://api-data.line.me/v2/bot/message/{message_id}/content"
    headers = {"Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"}
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code == 200:
            return resp.content
        print(f"[LINE] Download failed: HTTP {resp.status_code}")
    except Exception as e:
        print(f"[LINE] Download error: {e}")
    return None
