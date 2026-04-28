from telegram import Update
from telegram.ext import ContextTypes

from core.config import settings
from scraper.scheduler import scheduled_job_scrape_and_broadcast


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Xử lý lệnh /start từ người dùng.

    Gửi tin nhắn xác nhận bot đang hoạt động và hiển thị:
    - Channel Telegram nhận tin tuyển dụng
    - Danh sách các lệnh hỗ trợ

    Args:
        update (Update): Đối tượng chứa thông tin update từ Telegram.
        context (ContextTypes.DEFAULT_TYPE): Context của bot (không sử dụng trực tiếp).

    Returns:
        None
    """
    await update.effective_message.reply_text(
        "✅ Bot tìm việc làm đang chạy.\n"
        f"📢 Channel nhận tin: {settings.TELEGRAM_CHANNEL_ID}\n\n"
        "Lệnh:\n"
        "/jobs - Crawl ngay tin tuyển dụng và đăng lên channel"
    )


async def jobs_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Xử lý lệnh /jobs từ người dùng.

    Thực hiện:
    1. Thông báo bắt đầu crawl dữ liệu
    2. Gọi pipeline crawl + AI + lưu DB + broadcast
    3. Thông báo hoàn thành

    Args:
        update (Update): Đối tượng chứa thông tin update từ Telegram.
        context (ContextTypes.DEFAULT_TYPE): Context của bot (không sử dụng trực tiếp).

    Returns:
        None
    """
    await update.effective_message.reply_text(
        "🕐 Đang crawl tin tuyển dụng và đăng lên channel…"
    )

    await scheduled_job_scrape_and_broadcast()

    await update.effective_message.reply_text("✅ Xong.")
