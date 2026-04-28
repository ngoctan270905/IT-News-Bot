import asyncio
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, status
from telegram import Update
from telegram.ext import Application, CommandHandler
from bot.handlers import jobs_handler, start_handler # Updated import
from core.config import settings
from db.database import connect_to_mongo, close_mongo_connection, ensure_indexes
from scraper.scheduler import start_scheduler
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger(__name__)

tg_app = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()



@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Quản lý vòng đời (lifespan) của ứng dụng FastAPI.

    Khi app khởi động:
    1. Kết nối MongoDB và đảm bảo index
    2. Đăng ký Telegram bot handlers (/start, /jobs)
    3. Khởi tạo và start bot (chế độ webhook)
    4. Thiết lập webhook nếu có cấu hình WEBHOOK_URL
    5. Khởi động scheduler để crawl job định kỳ

    Khi app shutdown:
    - Dừng bot Telegram
    - Đóng kết nối MongoDB

    Args:
        app (FastAPI): Instance của ứng dụng FastAPI

    Yields:
        None: Cho phép ứng dụng chạy trong suốt vòng đời
    """

    # 1. Kết nối DB
    await connect_to_mongo()
    await ensure_indexes()
    logger.info("🗄️ Connected to MongoDB and ensured indexes")

    # 2. Cấu hình Bot Handlers
    tg_app.add_handler(CommandHandler("start", start_handler))
    tg_app.add_handler(CommandHandler("jobs", jobs_handler))
    logger.info("🤖 Telegram handlers registered")

    # 3. Khởi tạo bot (Webhook mode)
    await tg_app.initialize()
    await tg_app.start()
    logger.info("🚀 Telegram bot initialized and started")

    # 4. Thiết lập Webhook nếu có URL cấu hình
    if settings.WEBHOOK_URL:
        webhook_url = f"{settings.WEBHOOK_URL.rstrip('/')}/webhook"
        await tg_app.bot.set_webhook(url=webhook_url)
        logger.info(f"📡 Webhook set: {webhook_url}")
    else:
        logger.warning(
            "⚠️ WEBHOOK_URL chưa được cấu hình, bot sẽ không nhận được tin nhắn"
        )

    # 5. Khởi động Scheduler
    start_scheduler()
    logger.info("⏰ Scheduler started")

    logger.info("✅ Bot + Scheduler are ready")

    try:
        yield
    finally:
        # Dọn dẹp tài nguyên
        logger.info("🛑 Shutting down application...")

        await tg_app.stop()
        await tg_app.shutdown()
        await close_mongo_connection()

        logger.info("🧹 Cleanup completed")


app = FastAPI(lifespan=lifespan)


@app.post("/webhook")
async def telegram_webhook(request: Request):
    """Endpoint nhận update từ Telegram"""
    try:
        body = await request.body()

        if not body:
            return Response(status_code=status.HTTP_200_OK)

        data = json.loads(body.decode("utf-8"))

        # convert Telegram update
        update = Update.de_json(data, tg_app.bot)

        asyncio.create_task(tg_app.process_update(update))

        return Response(status_code=status.HTTP_200_OK)

    except Exception as e:
        print(f"❌ Lỗi xử lý webhook: {e}")
        return Response(status_code=status.HTTP_200_OK)
