"""
Voice-to-text using Gemini (supports AAC/m4a, mp3, wav, etc.)
Downloads audio from LINE Content API then transcribes via Gemini.
"""

import os
import base64
import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
_DEFAULT_MODEL = "gemini-2.5-flash"


def download_audio(message_id: str, channel_token: str) -> tuple[bytes, str] | tuple[None, None]:
    """Download audio from LINE Content API."""
    url = f"https://api-data.line.me/v2/bot/message/{message_id}/content"
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {channel_token}"}, timeout=20)
        r.raise_for_status()
        mime = r.headers.get("Content-Type", "audio/m4a")
        return r.content, mime
    except Exception as e:
        print(f"[STT] Download failed: {e}")
        return None, None


def _mime_to_gemini(mime: str) -> str:
    """Map MIME type to Gemini inlineData mimeType."""
    if "mp3" in mime or "mpeg" in mime:
        return "audio/mpeg"
    if "wav" in mime or "wave" in mime:
        return "audio/wav"
    if "ogg" in mime:
        return "audio/ogg"
    if "flac" in mime:
        return "audio/flac"
    if "aac" in mime or "m4a" in mime:
        return "audio/aac"
    return "audio/mpeg"


def transcribe(audio_bytes: bytes, mime: str) -> str:
    """Transcribe audio bytes to text using Gemini."""
    if not GEMINI_API_KEY or not audio_bytes:
        return ""
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{_DEFAULT_MODEL}:generateContent"
        f"?key={GEMINI_API_KEY}"
    )
    b64 = base64.b64encode(audio_bytes).decode("utf-8")
    gemini_mime = _mime_to_gemini(mime)
    body = {
        "contents": [{
            "parts": [
                {"text": "請把這段語音轉換成文字，只輸出轉錄內容，不要加任何說明或標點解釋。如果是中文請用繁體中文。"},
                {"inline_data": {"mime_type": gemini_mime, "data": b64}},
            ]
        }],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 2048},
    }
    try:
        r = requests.post(url, json=body, timeout=60)
        r.raise_for_status()
        data = r.json()
        candidates = data.get("candidates", [])
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        # Clean up common Gemini artifacts
        text = text.replace("**", "").strip()
        return text
    except Exception as e:
        print(f"[STT] Gemini error: {e}")
        return ""


def is_configured() -> bool:
    return bool(GEMINI_API_KEY)
