from telegram import Update
from telegram.ext import ContextTypes

from core.config import settings
from scraper.scheduler import scheduled_scrape_and_broadcast


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "✅ Bot đang chạy.\n"
        f"📢 Channel nhận tin: {settings.TELEGRAM_CHANNEL_ID}\n\n"
        "Lệnh:\n"
        "/news - Crawl ngay và đăng lên channel"
    )


async def news_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text("🕐 Đang crawl và đăng lên channel…")
    await scheduled_scrape_and_broadcast()
    await update.effective_message.reply_text("✅ Xong.")
