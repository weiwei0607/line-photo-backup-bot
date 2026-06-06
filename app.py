"""
圖片備份助手 — LINE Bot webhook server
自動備份群組圖片到 Google Drive
"""

import os
import re
import threading
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.webhooks import MessageEvent, TextMessageContent, ImageMessageContent, AudioMessageContent
from linebot.v3.messaging import Configuration, ApiClient, MessagingApi, TextMessage, ReplyMessageRequest

from config import LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, PHOTO_BACKUP_ENABLED, assert_config
from line_client import download_image
from drive_uploader import upload, is_configured as drive_configured
from sheets_logger import log_backup, get_summary
from note_storage import add_note, list_notes, search_notes, delete_note, is_configured as note_configured
from link_scraper import extract_urls, save_link, list_links, search_links, is_configured as link_configured
from translator import translate, parse_translate_command, is_configured as translate_configured
from speech_to_text import download_audio, transcribe, is_configured as stt_configured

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

    # 自動翻譯指令
    tc = parse_translate_command(text)
    if tc:
        target, src = tc
        if not translate_configured():
            _reply(reply_token, "❌ 翻譯功能尚未設定（缺少 GEMINI_API_KEY）")
            return
        result = translate(src, target)
        if result:
            _reply(reply_token, f"🌐 翻譯結果：\n{result}")
        else:
            _reply(reply_token, "❌ 翻譯失敗，請稍後再試")
        return

    # 自動抓連結
    urls = extract_urls(text)
    if urls and link_configured():
        member = "家人"
        try:
            import requests
            prof = requests.get(
                f"https://api.line.me/v2/bot/profile/{event.source.user_id}",
                headers={"Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"},
                timeout=5,
            ).json()
            member = prof.get("displayName", member)
        except Exception:
            pass
        saved = []
        for url in urls:
            if save_link(member, url):
                saved.append(url)
        if saved:
            _reply(reply_token, f"🔗 已儲存 {len(saved)} 個連結到連結庫")
            return

    if text == "連結庫":
        if not link_configured():
            _reply(reply_token, "❌ 連結庫尚未設定")
            return
        links = list_links(10)
        if not links:
            _reply(reply_token, "🔗 連結庫還沒有內容\n用法：直接貼網址到群組，我會自動存")
            return
        lines = ["🔗 連結庫（最近10則）："]
        for li in links:
            snippet = f" — {li['snippet'][:20]}" if li.get("snippet") else ""
            lines.append(f"• {li['date']} {li['title']}{snippet}")
        lines.append("\n🔍 找連結 關鍵字")
        _reply(reply_token, "\n".join(lines))
        return

    m = re.match(r"^(?:找連結|搜尋連結)\s+(.+)", text)
    if m:
        kw = m.group(1)
        if not link_configured():
            _reply(reply_token, "❌ 連結庫尚未設定")
            return
        results = search_links(kw)
        if not results:
            _reply(reply_token, f"🔍 找不到「{kw}」相關連結")
            return
        lines = [f"🔍 「{kw}」搜尋結果："]
        for r in results[:10]:
            lines.append(f"• {r['title']}\n  {r['url']}")
        _reply(reply_token, "\n".join(lines))
        return

    # 記事本
    if text == "記事本":
        if not note_configured():
            _reply(reply_token, "❌ 記事本尚未設定")
            return
        notes = list_notes(10)
        if not notes:
            _reply(reply_token, "📝 記事本還沒有內容\n用法：記事 標題 內容")
            return
        lines = ["📝 記事本（最近10則）："]
        for n in notes:
            tags = f" [{n['tags']}]" if n.get("tags") else ""
            lines.append(f"• {n['date']} {n['title']}{tags}")
        lines.append("\n🔍 找記事 關鍵字\n🗑️ 刪除記事 標題")
        _reply(reply_token, "\n".join(lines))
        return

    m = re.match(r"^(?:記事|筆記)\s+(.+)", text)
    if m:
        rest = m.group(1)
        parts = rest.split(None, 1)
        if len(parts) < 2:
            _reply(reply_token, "用法：記事 標題 內容")
            return
        title, content = parts[0], parts[1]
        member = "家人"
        try:
            import requests
            prof = requests.get(
                f"https://api.line.me/v2/bot/profile/{event.source.user_id}",
                headers={"Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"},
                timeout=5,
            ).json()
            member = prof.get("displayName", member)
        except Exception:
            pass
        ok = add_note(member, title, content)
        _reply(reply_token, f"✅ 已新增記事「{title}」" if ok else "❌ 新增失敗")
        return

    m = re.match(r"^(?:找記事|搜尋記事|記事搜尋)\s+(.+)", text)
    if m:
        kw = m.group(1)
        results = search_notes(kw)
        if not results:
            _reply(reply_token, f"🔍 找不到「{kw}」相關記事")
            return
        lines = [f"🔍 「{kw}」搜尋結果："]
        for r in results[:10]:
            lines.append(f"• {r['date']} {r['title']} — {r['content'][:30]}...")
        _reply(reply_token, "\n".join(lines))
        return

    m = re.match(r"^(?:刪除記事)\s+(.+)", text)
    if m:
        title = m.group(1)
        ok = delete_note(title)
        _reply(reply_token, f"🗑️ 已刪除「{title}」" if ok else f"❌ 找不到「{title}」")
        return

    if text in ["說明", "help", "指令"]:
        _reply(reply_token, (
            "📸 圖片備份助手\n"
            "只要傳圖片到群組，我就自動備份到 Google Drive！\n\n"
            "📋 記事本：\n"
            "• 記事 標題 內容\n"
            "• 記事本 — 查看最近記事\n"
            "• 找記事 關鍵字\n"
            "• 刪除記事 標題\n\n"
            "🔗 連結庫：\n"
            "• 直接貼網址 — 自動存標題和摘要\n"
            "• 連結庫 — 查看最近連結\n"
            "• 找連結 關鍵字\n\n"
            "🌐 翻譯：\n"
            "• 翻譯 你好 → 翻成中文\n"
            "• 翻成英文 你好\n"
            "• 日文翻譯 你好\n\n"
            "🎙️ 語音轉文字：\n"
            "• 直接傳語音訊息 → 自動轉文字\n\n"
            "📊 統計：\n"
            "• 備份狀態 — 查看今日備份統計"
        ))


@handler.add(MessageEvent, message=AudioMessageContent)
def handle_audio(event: MessageEvent):
    """Transcribe voice messages to text via Gemini."""
    if not stt_configured():
        return
    message_id = event.message.id
    reply_token = event.reply_token

    def _do():
        data, mime = download_audio(message_id, LINE_CHANNEL_ACCESS_TOKEN)
        if not data:
            _reply(reply_token, "❌ 語音下載失敗")
            return
        text = transcribe(data, mime)
        if text:
            _reply(reply_token, f"🎙️ 語音轉文字：\n{text}")
        else:
            _reply(reply_token, "❌ 語音轉文字失敗，請確保語音清晰再試一次")

    threading.Thread(target=_do, daemon=True).start()


@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image(event: MessageEvent):
    """Auto-backup received images to Google Drive."""
    if not PHOTO_BACKUP_ENABLED:
        return
    if not drive_configured():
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
    return {
        "status": "ok",
        "backup_enabled": PHOTO_BACKUP_ENABLED,
        "drive_configured": drive_configured(),
        "note_configured": note_configured(),
        "link_configured": link_configured(),
        "translate_configured": translate_configured(),
        "stt_configured": stt_configured(),
    }


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
