import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from telegram import Update
from telegram.ext import Application, CommandHandler

from bot.handlers import news_handler, start_handler
from core.config import settings
from db.database import connect_to_mongo, close_mongo_connection, ensure_indexes
from scraper.scheduler import start_scheduler


tg_app = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Kết nối DB
    await connect_to_mongo()
    await ensure_indexes()

    # 2. Cấu hình Bot Handlers
    tg_app.add_handler(CommandHandler("start", start_handler))
    tg_app.add_handler(CommandHandler("news", news_handler))

    # 3. Khởi tạo bot (Webhook mode)
    await tg_app.initialize()
    await tg_app.start()
    
    # 4. Thiết lập Webhook nếu có URL cấu hình
    if settings.WEBHOOK_URL:
        webhook_url = f"{settings.WEBHOOK_URL.rstrip('/')}/webhook"
        await tg_app.bot.set_webhook(url=webhook_url)
        print(f"📡 Webhook đã được thiết lập: {webhook_url}")
    else:
        print("⚠️ Cảnh báo: WEBHOOK_URL chưa được cấu hình, bot sẽ không nhận được tin nhắn.")

    # 5. Khởi động Scheduler
    start_scheduler()
    print("🚀 Bot + Scheduler đã sẵn sàng.")
    
    try:
        yield
    finally:
        # Dọn dẹp tài nguyên
        await tg_app.stop()
        await tg_app.shutdown()
        await close_mongo_connection()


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

        # xử lý async không block webhook
        asyncio.create_task(tg_app.process_update(update))

        return Response(status_code=status.HTTP_200_OK)

    except Exception as e:
        print(f"❌ Lỗi xử lý webhook: {e}")
        return Response(status_code=status.HTTP_200_OK)
