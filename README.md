# Telegram IT Bot

Bot Telegram tự động crawl tin tức IT từ nhiều nguồn, tóm tắt nội dung bằng AI và đăng digest lên Telegram channel theo lịch hằng ngày hoặc theo lệnh thủ công.

## Tính năng

- Crawl tin tức từ RSS và HTML source.
- Lọc bài trùng bằng MongoDB.
- Tóm tắt ngắn bằng tiếng Việt và gán chủ đề bằng Gemini (tùy chọn).
- Gửi bản tin dạng digest đẹp lên Telegram channel.
- Chạy tự động theo lịch với APScheduler.
- Hỗ trợ trigger thủ công bằng lệnh `/news`.
- Chạy ở chế độ webhook với FastAPI.

## Stack công nghệ

- Python
- FastAPI
- python-telegram-bot
- APScheduler
- MongoDB
- BeautifulSoup4
- feedparser
- Google Gemini API

## Nguồn dữ liệu hiện có

- Hacker News
- Dev.to
- GitHub Trending
- InfoQ
- TechCrunch

## Cấu trúc thư mục

```text
telegram-it-bot/
├── bot/
│   ├── broadcaster.py
│   └── handlers.py
├── core/
│   └── config.py
├── db/
│   └── database.py
├── scraper/
│   ├── scheduler.py
│   ├── scraper.py
│   └── sources.py
├── main.py
└── requirements.txt
```

## Cách hoạt động

1. FastAPI nhận update từ Telegram qua endpoint `/webhook`.
2. Bot xử lý các lệnh như `/start` và `/news`.
3. Scheduler chạy job theo giờ cấu hình để crawl bài mới.
4. Mỗi bài mới được kiểm tra trùng theo `url` trong MongoDB.
5. Nếu có `GEMINI_API_KEY`, hệ thống sẽ tóm tắt tiếng Việt và phân loại topic.
6. Các bài mới được gom thành digest và đăng lên Telegram channel.

## Yêu cầu hệ thống

- Python 3.11 trở lên
- MongoDB đang hoạt động
- Telegram bot token
- Telegram channel ID hoặc username dạng `@channel_name`
- Public URL cho webhook khi chạy thực tế

## Cài đặt

### 1. Clone dự án

```bash
git clone <repo-url>
cd telegram-it-bot
```

### 2. Tạo môi trường ảo

```bash
python -m venv venv
```

Windows:

```bash
venv\Scripts\activate
```

macOS / Linux:

```bash
source venv/bin/activate
```

### 3. Cài dependencies

```bash
pip install -r requirements.txt
```

Nếu chạy app và gặp lỗi thiếu `pydantic_settings`, cài thêm:

```bash
pip install pydantic-settings
```

## Cấu hình môi trường

Tạo file `.env` ở thư mục gốc:

```env
PROJECT_NAME=Telegram IT Bot
ENVIRONMENT=development
API_V1_STR=/api/v1

TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHANNEL_ID=@your_channel

SCHEDULE_HOUR=15
SCHEDULE_MINUTE=1
TIMEZONE=Asia/Ho_Chi_Minh

MONGODB_URL=mongodb://localhost:27017
DATABASE_NAME=telegram_it_bot

GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash

WEBHOOK_URL=https://your-domain-or-ngrok-url
```

## Ý nghĩa các biến môi trường

| Biến | Bắt buộc | Mô tả |
|---|---|---|
| `PROJECT_NAME` | Có | Tên dự án |
| `ENVIRONMENT` | Có | Môi trường chạy, ví dụ `development` hoặc `production` |
| `API_V1_STR` | Có | Prefix API, hiện tại chủ yếu để cấu hình ứng dụng |
| `TELEGRAM_BOT_TOKEN` | Có | Token bot lấy từ BotFather |
| `TELEGRAM_CHANNEL_ID` | Có | Channel nhận digest, ví dụ `@my_channel` |
| `SCHEDULE_HOUR` | Không | Giờ chạy scheduler hằng ngày |
| `SCHEDULE_MINUTE` | Không | Phút chạy scheduler hằng ngày |
| `TIMEZONE` | Không | Múi giờ cho scheduler |
| `MONGODB_URL` | Có | Chuỗi kết nối MongoDB |
| `DATABASE_NAME` | Có | Tên database sử dụng |
| `GEMINI_API_KEY` | Không | API key Gemini để tóm tắt và phân loại bài |
| `GEMINI_MODEL` | Không | Model Gemini dùng để summarize |
| `WEBHOOK_URL` | Không nhưng nên có | URL public để Telegram gọi webhook |

## Chạy local

Khởi động ứng dụng:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Webhook endpoint:

```text
POST /webhook
```

Nếu `WEBHOOK_URL` được cấu hình, ứng dụng sẽ tự gọi Telegram API để set webhook về:

```text
{WEBHOOK_URL}/webhook
```

## Chạy với ngrok khi phát triển

Nếu chạy local và cần Telegram gọi được webhook:

```bash
ngrok http 8000
```

Sau đó cập nhật `WEBHOOK_URL` bằng URL public từ ngrok, ví dụ:

```env
WEBHOOK_URL=https://abc123.ngrok-free.app
```

Khởi động lại app để bot tự set webhook mới.

## Lệnh bot hiện có

- `/start`: kiểm tra bot đang hoạt động và hiển thị channel đích.
- `/news`: crawl ngay lập tức và đăng các bài mới lên channel.

## Scheduler

Scheduler được khởi động cùng ứng dụng và chạy job `scheduled_scrape_and_broadcast()` theo `CronTrigger`.

Mặc định trong code hiện tại:

- `SCHEDULE_HOUR=15`
- `SCHEDULE_MINUTE=1`
- `TIMEZONE=Asia/Ho_Chi_Minh`

Bạn nên override các giá trị này trong `.env` theo nhu cầu thực tế.

## Dữ liệu lưu trong MongoDB

Collection chính: `articles`

Mỗi document gồm các trường chính:

- `title`
- `url`
- `source`
- `summary`
- `topic`
- `published_at`
- `sent_to_channel`

Index hiện có:

- Unique index cho `url`
- Index giảm dần cho `published_at`

## Phân loại chủ đề

Khi Gemini được bật, bài viết sẽ được gán vào một trong các nhóm:

- `AI`
- `Dev Tools`
- `Security`
- `Web Dev`
- `Mobile Dev`
- `Cloud`
- `Big Data`
- `Blockchain`
- `General IT`

Nếu không cấu hình Gemini, hệ thống sẽ dùng tiêu đề làm tóm tắt mặc định và gán topic `General IT`.

## Ghi chú triển khai

- Dự án hiện được thiết kế theo webhook mode, không phải polling mode.
- Nếu `WEBHOOK_URL` để trống, bot vẫn chạy nhưng sẽ không nhận được tin nhắn từ Telegram.
- Bot cần được thêm vào channel và có quyền đăng bài.
- Với Gemini, code hiện tại có `sleep` ngắn giữa các request để giảm nguy cơ rate limit.

## Hướng mở rộng

- Thêm nguồn tin trong `scraper/sources.py`
- Thêm endpoint health check
- Thêm logging chuẩn thay cho `print`
- Thêm test cho scraper, database và bot handlers
- Đánh dấu `sent_to_channel=True` sau khi gửi thành công

## Tệp quan trọng

- [main.py](/F:/telegram-it-bot/main.py)
- [core/config.py](/F:/telegram-it-bot/core/config.py)
- [scraper/scraper.py](/F:/telegram-it-bot/scraper/scraper.py)
- [scraper/scheduler.py](/F:/telegram-it-bot/scraper/scheduler.py)
- [bot/handlers.py](/F:/telegram-it-bot/bot/handlers.py)
- [bot/broadcaster.py](/F:/telegram-it-bot/bot/broadcaster.py)
- [db/database.py](/F:/telegram-it-bot/db/database.py)
