# 📸 圖片備份助手 — LINE Photo Backup Bot

自動備份 LINE 群組圖片到 Google Drive，解決 LINE 照片不再永久保存的問題。

## 功能

- 群組內傳圖片 → **自動上傳 Google Drive**
- 每天統計備份張數與大小
- 可選：記錄備份紀錄到 Google Sheets
- 📝 記事本：記事 / 找記事 / 刪除記事（存在 Google Sheets）
- 🔗 連結庫：貼網址自動存標題與摘要，可用關鍵字搜尋
- 🌐 翻譯：`翻譯 你好`、`翻成英文 Hello`、`日文翻譯 你好`（需 Gemini API key）
- 🎙️ 語音轉文字：傳語音訊息自動轉錄（需 Gemini API key）
- 完全開源，無硬編碼密鑰

## 快速開始

### 1. 建立 LINE Bot

1. [LINE Developers Console](https://developers.line.biz/)
2. 建立 Provider → 建立 Messaging API Channel
3. 複製 **Channel access token** 和 **Channel secret**

### 2. 建立 Google Cloud Service Account

1. [Google Cloud Console](https://console.cloud.google.com/)
2. 建立專案 → 啟用 **Google Drive API** + **Google Sheets API**
3. IAM & Admin → Service Accounts → 建立
4. Keys → Add Key → JSON → 下載
5. Base64 編碼：
   ```bash
   cat your-service-account.json | base64
   ```

### 3. 建立 Google Drive 資料夾

1. 在 Google Drive 建立一個資料夾
2. **分享給 Service Account 的 email**（例如 `backup@your-project.iam.gserviceaccount.com`）
3. 複製資料夾 ID（URL 中 `folders/` 後面的字串）

### 4. 部署

#### Render（推薦，免費）

```bash
# 本地測試
pip install -r requirements.txt
export LINE_CHANNEL_ACCESS_TOKEN="..."
export LINE_CHANNEL_SECRET="..."
export GOOGLE_DRIVE_CREDENTIALS_BASE64="..."
export GOOGLE_DRIVE_FOLDER_ID="..."
python app.py
```

#### 環境變數

| 變數 | 說明 | 必填 |
|------|------|------|
| `LINE_CHANNEL_ACCESS_TOKEN` | LINE Bot token | ✅ |
| `LINE_CHANNEL_SECRET` | LINE Bot secret | ✅ |
| `GOOGLE_DRIVE_CREDENTIALS_BASE64` | Service Account JSON base64 | ✅ |
| `GOOGLE_DRIVE_FOLDER_ID` | Drive 資料夾 ID | ✅ |
| `GOOGLE_SHEET_ID` | 備份紀錄 / 記事本 / 連結庫 Sheet ID | ❌ |
| `GEMINI_API_KEY` | Gemini API key（翻譯、語音轉文字） | ❌ |
| `PHOTO_BACKUP_ENABLED` | `true`/`false` | ❌ 預設 true |

> 記事本與連結庫會寫入同一個 Google Sheet，請先在該 Sheet 手動建立 `圖片備份`、`記事本`、`連結庫` 三個分頁（tab）。

### 5. 設定 Webhook

LINE Developers → Messaging API → Webhook URL：
```
https://your-app.onrender.com/callback
```

## 指令

| 指令 | 功能 |
|------|------|
| 傳圖片 | 自動備份到 Google Drive |
| 傳語音訊息 | 自動語音轉文字 |
| `備份狀態` | 顯示今日備份統計 |
| `記事 標題 內容` | 新增記事 |
| `記事本` | 查看最近記事 |
| `找記事 關鍵字` | 搜尋記事 |
| `刪除記事 標題` | 刪除記事 |
| 直接貼網址 | 自動存入連結庫 |
| `連結庫` | 查看最近連結 |
| `找連結 關鍵字` | 搜尋連結 |
| `翻譯 文字` | 翻成中文 |
| `翻成英文 文字` / `日文翻譯 文字` | 翻成指定語言 |
| `說明` | 顯示使用說明 |

## 技術架構

```
LINE 群組傳圖片
    ↓
/callback (Flask webhook)
    ↓
下載圖片 (LINE Content API)
    ↓
上傳 Google Drive (Service Account)
    ↓
記錄 Sheets (可選)
```

## License

MIT
