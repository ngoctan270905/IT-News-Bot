# Production Fixes

Tài liệu này mô tả cách xử lý 7 vấn đề chính của dự án trước khi đưa lên production.

## 1. Webhook chưa xác thực nguồn gửi

### Vấn đề

Endpoint `/webhook` hiện nhận mọi request `POST` mà không xác thực request đó có thực sự đến từ Telegram hay không.

### Cách fix

- Tạo một biến môi trường mới: `TELEGRAM_WEBHOOK_SECRET`.
- Khi set webhook, truyền thêm `secret_token`.
- Ở endpoint `/webhook`, kiểm tra header `X-Telegram-Bot-Api-Secret-Token`.
- Nếu header sai hoặc thiếu, trả về `403 Forbidden`.

### Hướng triển khai

Trong `core/config.py`:

```python
TELEGRAM_WEBHOOK_SECRET: str
```

Khi set webhook trong `main.py`:

```python
await tg_app.bot.set_webhook(
    url=webhook_url,
    secret_token=settings.TELEGRAM_WEBHOOK_SECRET,
)
```

Khi nhận webhook:

```python
secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
if secret != settings.TELEGRAM_WEBHOOK_SECRET:
    return Response(status_code=status.HTTP_403_FORBIDDEN)
```

### Kết quả mong muốn

- Chỉ Telegram mới gửi update hợp lệ vào bot.
- Giảm nguy cơ bị spam request giả.

## 2. Scheduler chạy trong web process

### Vấn đề

Scheduler đang khởi động cùng FastAPI app. Nếu deploy nhiều instance hoặc nhiều worker, mỗi instance sẽ tự chạy scheduler riêng và gây job trùng.

### Cách fix

- Tách scheduler thành process riêng.
- Web app chỉ xử lý webhook/API.
- Một worker riêng chịu trách nhiệm chạy job crawl định kỳ.

### Hướng triển khai

- Giữ `scheduled_scrape_and_broadcast()` như business logic dùng chung.
- Tạo file mới, ví dụ `run_scheduler.py`, chỉ để start `AsyncIOScheduler`.
- Không gọi `start_scheduler()` trong `main.py` nữa.
- Khi deploy:
  - Service 1: chạy `uvicorn main:app`
  - Service 2: chạy `python run_scheduler.py`

### Gợi ý tối ưu hơn

- Nếu muốn bền hơn nữa, chuyển sang Celery, RQ hoặc APScheduler + persistent job store.

### Kết quả mong muốn

- Chỉ có một scheduler chạy.
- Tránh gửi bài trùng khi scale app.

## 3. Chưa cập nhật trạng thái `sent_to_channel`

### Vấn đề

Code có field `sent_to_channel=False` nhưng không cập nhật thành `True` sau khi gửi thành công. Nếu gửi lỗi giữa chừng, dữ liệu đã lưu nhưng không có cơ chế retry đáng tin cậy.

### Cách fix

- Sau khi gửi thành công, update các bài tương ứng thành `sent_to_channel=True`.
- Nếu gửi lỗi, giữ nguyên `False`.
- Tạo job retry cho các bài chưa gửi.

### Hướng triển khai

Sau khi `broadcast_new_articles(...)` thành công:

```python
urls = [article["url"] for article in new_articles]
await db.articles.update_many(
    {"url": {"$in": urls}},
    {"$set": {"sent_to_channel": True, "sent_at": datetime.now(timezone.utc)}},
)
```

### Nên làm thêm

- Tách 2 bước rõ ràng:
  - `scrape_and_store()`
  - `broadcast_unsent_articles()`
- Scheduler có thể chạy:
  - job crawl bài mới
  - job gửi lại các bài `sent_to_channel=False`

### Kết quả mong muốn

- Không mất bài khi Telegram send lỗi.
- Có khả năng retry an toàn.

## 4. Thiếu dependency `pydantic-settings`

### Vấn đề

`core/config.py` đang import `pydantic_settings` nhưng `requirements.txt` chưa khai báo package này. Production deploy mới có thể fail ngay khi start app.

### Cách fix

Thêm dòng sau vào `requirements.txt`:

```txt
pydantic-settings>=2,<3
```

### Nên làm

- Pin version cụ thể nếu muốn build reproducible hơn.
- Rebuild lại môi trường từ đầu để chắc chắn app chạy được chỉ với `requirements.txt`.

### Kết quả mong muốn

- Máy mới hoặc container mới có thể cài và chạy app ổn định.

## 5. `asyncio.create_task(...)` làm mất update khi task lỗi hoặc process restart

### Vấn đề

Webhook hiện trả `200` ngay rồi đẩy xử lý sang background task trong memory. Nếu task fail hoặc process restart trước khi xử lý xong, Telegram sẽ không retry nữa vì đã nhận `200`.

### Cách fix

Có 2 hướng:

### Hướng A: Xử lý trực tiếp trong request

Phù hợp nếu logic xử lý webhook nhẹ:

```python
await tg_app.process_update(update)
return Response(status_code=status.HTTP_200_OK)
```

### Hướng B: Đưa update vào queue bền vững

Phù hợp production thật:

- Webhook chỉ validate request và đẩy payload vào queue.
- Worker riêng đọc queue và xử lý update.
- Queue có retry và persistence.

Ví dụ công nghệ:

- Redis + RQ
- Celery + Redis/RabbitMQ
- Kafka nếu hệ thống lớn hơn

### Khuyến nghị

Với dự án này, nếu số lượng update thấp, có thể bắt đầu bằng hướng A để đơn giản và an toàn hơn hiện tại.

### Kết quả mong muốn

- Không ack thành công trước khi công việc thực sự được nhận và xử lý an toàn.

## 6. Logging và quan sát hệ thống còn yếu

### Vấn đề

Code đang dùng `print(...)` và nhiều chỗ `except Exception` rồi bỏ qua. Production sẽ rất khó debug, khó alert và khó truy vết lỗi.

### Cách fix

- Thay `print(...)` bằng `logging`.
- Dùng logger theo module:

```python
import logging

logger = logging.getLogger(__name__)
```

- Ghi log có ngữ cảnh:
  - source name
  - article url
  - Telegram channel id
  - exception message

### Hướng triển khai

- Tạo cấu hình logging chung, ví dụ `logging.basicConfig(...)` hoặc dictConfig.
- Các chỗ như fetch lỗi, Gemini lỗi, broadcast lỗi nên dùng:

```python
logger.exception("Broadcast failed", extra={"channel_id": channel_id})
```

### Nên làm thêm

- Thêm endpoint `/health`.
- Thêm `/ready` nếu deploy với orchestration.
- Nếu dùng production platform, đẩy log về stdout JSON hoặc hệ thống log tập trung.

### Kết quả mong muốn

- Dễ debug lỗi thực tế.
- Có thể theo dõi tình trạng app rõ ràng hơn.

## 7. Crawl và summarize đang chạy tuần tự, hiệu năng thấp

### Vấn đề

Hiện tại hệ thống crawl từng nguồn, xử lý từng bài, summarize từng bài, rồi `sleep(2)` mỗi lần. Khi số bài tăng, job sẽ chạy rất lâu.

### Cách fix

- Crawl nhiều nguồn song song bằng `asyncio.gather`.
- Giới hạn đồng thời khi gọi Gemini bằng `asyncio.Semaphore`.
- Chỉ `sleep/retry` khi thực sự gặp rate limit, không sleep cứng mọi bài.

### Hướng triển khai

Ví dụ crawl song song:

```python
tasks = [
    fetch_rss(source) if source["type"] == "rss" else fetch_html(source)
    for source in IT_SOURCES
]
results = await asyncio.gather(*tasks, return_exceptions=True)
```

Ví dụ giới hạn số request AI đồng thời:

```python
semaphore = asyncio.Semaphore(3)

async def summarize_with_limit(title: str, content: str):
    async with semaphore:
        return await summarize_vi(title, content)
```

### Nên làm thêm

- Retry có backoff cho Gemini và HTTP source.
- Timeout riêng cho từng nguồn.
- Cache hoặc bỏ qua summarize cho source ít giá trị.

### Kết quả mong muốn

- Job chạy nhanh hơn.
- Ít nguy cơ chồng lịch.
- Dễ mở rộng khi thêm nguồn tin.

## Thứ tự ưu tiên nên làm

1. Fix webhook secret.
2. Fix trạng thái `sent_to_channel` và retry.
3. Tách scheduler khỏi web app.
4. Thêm `pydantic-settings` vào dependencies.
5. Bỏ `asyncio.create_task(...)` kiểu fire-and-forget trong webhook.
6. Chuẩn hóa logging và health check.
7. Tối ưu hiệu năng crawl/summarize.

## Mức tối thiểu để gọi là production-ready hơn

- Webhook có secret token
- Có logging chuẩn
- Có health check
- Có 1 scheduler riêng
- Có retry hoặc recovery cho bài chưa gửi
- Dependencies đầy đủ và tái tạo được
- Không mất update chỉ vì process restart
