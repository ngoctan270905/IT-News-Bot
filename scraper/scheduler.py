from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from scraper import scrape_all
from bot.broadcaster import broadcast_new_articles
from core.config import settings
from db.database import db_manager, connect_to_mongo

scheduler = AsyncIOScheduler(timezone=settings.TIMEZONE)

async def scheduled_scrape_and_broadcast():
    """Task chạy mỗi 24h: crawl → AI tóm tắt → broadcast."""

    print("🕐 Bắt đầu crawl tin tức IT...")
    if db_manager.client is None:
        await connect_to_mongo()
    new_articles = await scrape_all()
    print(f"✅ Crawl xong: {len(new_articles)} bài mới")

    if new_articles:
        await broadcast_new_articles(settings.TELEGRAM_CHANNEL_ID, new_articles)
        print(f"📢 Đã gửi {len(new_articles)} bài lên channel")

def start_scheduler():
    scheduler.add_job(
        scheduled_scrape_and_broadcast,
        trigger=CronTrigger(hour=settings.SCHEDULE_HOUR, minute=settings.SCHEDULE_MINUTE),
        id="daily_it_scrape",
        replace_existing=True,
    )
    scheduler.start()
    print(f"⏰ Scheduler đã khởi động - chạy lúc {settings.SCHEDULE_HOUR:02d}:{settings.SCHEDULE_MINUTE:02d} hằng ngày")
