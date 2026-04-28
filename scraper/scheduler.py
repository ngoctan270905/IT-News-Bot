from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import logging
from scraper import scrape_all
from bot.broadcaster import broadcast_new_jobs
from core.config import settings
from db.database import db_manager, connect_to_mongo

scheduler = AsyncIOScheduler(timezone=settings.TIMEZONE)

logger = logging.getLogger(__name__)

async def scheduled_job_scrape_and_broadcast():
    """
    Tác vụ chạy định kỳ:
    - Kết nối MongoDB nếu chưa có kết nối
    - Crawl các tin tuyển dụng mới
    - Broadcast các job mới lên Telegram channel

    Raises:
        Exception: Nếu có lỗi xảy ra trong quá trình crawl hoặc broadcast.
    """
    try:
        logger.info("🕐 Start scraping jobs...")

        if db_manager.client is None:
            await connect_to_mongo()
            logger.info("🔌 Connected to MongoDB")

        new_jobs = await scrape_all()
        logger.info(f"✅ Scraped {len(new_jobs)} new jobs")

        if new_jobs:
            await broadcast_new_jobs(settings.TELEGRAM_CHANNEL_ID, new_jobs)
            logger.info(f"📢 Broadcasted {len(new_jobs)} jobs to channel")
        else:
            logger.info("📭 No new jobs found")

    except Exception:
        logger.exception("❌ Error during scheduled job execution")
        raise



def start_scheduler():
    """
    Khởi động scheduler và đăng ký job cào + phát job hàng ngày.

    Hàm này thực hiện:
    - Thêm job `scheduled_job_scrape_and_broadcast` vào scheduler
    - Thiết lập lịch chạy theo giờ/phút cấu hình trong settings
    - Khởi động scheduler
    - Ghi log khi khởi động thành công

    Raises:
        Exception: Nếu xảy ra lỗi trong quá trình thiết lập hoặc khởi động scheduler.
    """
    try:
        scheduler.add_job(
            scheduled_job_scrape_and_broadcast,
            trigger=CronTrigger(
                hour=settings.SCHEDULE_HOUR,
                minute=settings.SCHEDULE_MINUTE
            ),
            id="daily_job_scrape",
            replace_existing=True,
        )

        scheduler.start()

        logger.info(
            f"⏰ Scheduler started - runs at "
            f"{settings.SCHEDULE_HOUR:02d}:{settings.SCHEDULE_MINUTE:02d} daily"
        )

    except Exception as e:
        logger.exception("❌ Failed to start scheduler")
        raise