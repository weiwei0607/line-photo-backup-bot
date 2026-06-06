"""
圖片備份助手 — LINE Bot webhook server
自動備份群組圖片到 Google Drive
"""

import os
import threading
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.webhooks import MessageEvent, TextMessageContent, ImageMessageContent
from linebot.v3.messaging import Configuration, ApiClient, MessagingApi, TextMessage, ReplyMessageRequest

from config import LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, PHOTO_BACKUP_ENABLED, assert_config
from line_client import download_image
from drive_uploader import upload, is_configured
from sheets_logger import log_backup, get_summary

assert_config()

app = Flask(__name__)
handler = WebhookHandler(LINE_CHANNEL_SECRET)
configuration = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)


def _reply(reply_token: str, text: str):
    """Reply via LINE API using raw requests (avoid SDK hang issues)."""
    try:
        import requests
        requests.post(
            "https://api.line.me/v2/bot/message/reply",
            headers={
                "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json={"replyToken": reply_token, "messages": [{"type": "text", "text": text}]},
            timeout=15,
        )
    except Exception as e:
        print(f"[Reply] Failed: {e}")


@handler.add(MessageEvent, message=TextMessageContent)
def handle_text(event: MessageEvent):
    text = event.message.text.strip()
    reply_token = event.reply_token

    if text in ["備份狀態", "照片備份", "圖片備份狀態", "備份統計"]:
        _reply(reply_token, get_summary())
        return

    if text in ["說明", "help", "指令"]:
        _reply(reply_token, (
            "📸 圖片備份助手\n"
            "只要傳圖片到群組，我就自動備份到 Google Drive！\n\n"
            "指令：\n"
            "• 備份狀態 — 查看今日備份統計\n"
            "• 說明 — 顯示這則說明"
        ))


@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image(event: MessageEvent):
    """Auto-backup received images to Google Drive."""
    if not PHOTO_BACKUP_ENABLED:
        return
    if not is_configured():
        print("[Backup] Drive not configured, skipping")
        return

    message_id = event.message.id
    user_id = getattr(event.source, "user_id", "")
    # Try to get display name; fallback to "家人"
    member = "家人"
    try:
        with ApiClient(configuration) as api_client:
            profile = MessagingApi(api_client).get_profile(user_id)
            member = profile.display_name or member
    except Exception:
        pass

    def _do():
        content = download_image(message_id)
        if not content:
            return

        from datetime import datetime, timezone, timedelta
        tz = timezone(timedelta(hours=8))
        ts = datetime.now(tz).strftime("%Y%m%d_%H%M%S")
        safe = member.replace(" ", "_").replace("/", "_")
        filename = f"{ts}_{safe}_{message_id[:8]}.jpg"

        result = upload(filename, content)
        if result:
            log_backup(member, filename, result.get("id", ""), result.get("webViewLink", ""), len(content))
            print(f"[Backup] {member} → {result.get('webViewLink')}")

    threading.Thread(target=_do, daemon=True).start()


@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK", 200


@app.route("/", methods=["GET"])
def health():
    return {"status": "ok", "backup_enabled": PHOTO_BACKUP_ENABLED, "drive_configured": is_configured()}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
