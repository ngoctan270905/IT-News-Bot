from __future__ import annotations
from datetime import datetime
import html
import logging
from telegram import Bot
from core.config import settings
from scraper.sources import JOB_SOURCES

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)

logger = logging.getLogger(__name__)


def _clip(text: str, max_len: int) -> str:
    """
    Cắt ngắn chuỗi văn bản nếu vượt quá độ dài cho phép.

    - Loại bỏ khoảng trắng đầu/cuối.
    - Nếu độ dài <= max_len: trả về nguyên bản.
    - Nếu dài hơn: cắt bớt và thêm dấu "…" ở cuối.

    Args:
        text (str): Chuỗi đầu vào (có thể None hoặc rỗng).
        max_len (int): Độ dài tối đa cho phép.

    Returns:
        str: Chuỗi đã được cắt gọn, đảm bảo không vượt quá max_len.
    """
    t = (text or "").strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 1].rstrip() + "…"

def _escape(text: str) -> str:
    """
    Escape các ký tự HTML trong chuỗi để hiển thị an toàn trên Telegram.

    - Chuyển các ký tự đặc biệt như <, >, &, " thành dạng HTML entity.
    - Tránh lỗi format khi sử dụng parse_mode="HTML".

    Args:
        text (str): Chuỗi đầu vào (có thể None hoặc rỗng).

    Returns:
        str: Chuỗi đã được escape, an toàn để render trong HTML.
    """
    return html.escape((text or "").strip(), quote=True)


def _split_telegram_messages(text: str, limit: int = 3900) -> list[str]:
    """
    Chia nhỏ nội dung văn bản thành nhiều phần để phù hợp với giới hạn ký tự của Telegram.

    Telegram giới hạn tối đa ~4096 ký tự mỗi message. Hàm này sử dụng
    ngưỡng an toàn (mặc định 3900) để tránh lỗi khi gửi.

    Nguyên tắc hoạt động:
    - Giữ nguyên định dạng xuống dòng (không cắt giữa dòng).
    - Nếu nội dung ngắn hơn giới hạn → trả về 1 phần duy nhất.
    - Nếu dài hơn → chia thành nhiều phần theo từng dòng.

    Args:
        text (str): Nội dung cần gửi (có thể None hoặc rỗng).
        limit (int): Số ký tự tối đa cho mỗi phần (mặc định 3900).

    Returns:
        list[str]: Danh sách các đoạn text đã được chia nhỏ,
                   mỗi đoạn đảm bảo không vượt quá giới hạn.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return [text]

    parts: list[str] = []
    cur: list[str] = []
    cur_len = 0

    for line in text.splitlines(True):  # giữ cả ký tự xuống dòng
        if cur_len + len(line) > limit and cur:
            parts.append("".join(cur).rstrip())
            cur = []
            cur_len = 0
        cur.append(line)
        cur_len += len(line)

    if cur:
        parts.append("".join(cur).rstrip())

    return parts


async def broadcast_new_jobs(channel_id: str, jobs: list[dict]) -> None:
    """
    Gửi danh sách job mới lên Telegram channel.

    Quy trình:
    1. Kiểm tra danh sách job (nếu rỗng thì bỏ qua)
    2. Tạo header (ngày, số job, số nguồn)
    3. Format từng job thành message HTML an toàn
    4. Ghép thành message hoàn chỉnh
    5. Chia nhỏ message nếu vượt giới hạn Telegram
    6. Gửi lần lượt từng phần

    Args:
        channel_id (str): ID của Telegram channel
        jobs (list[dict]): Danh sách job mới cần broadcast

    Raises:
        Exception: Nếu lỗi xảy ra trong quá trình gửi message
    """

    if not jobs:
        logger.info("📭 No jobs to broadcast")
        return

    now = datetime.now().strftime("%d/%m/%Y")
    source_count = len(JOB_SOURCES)
    job_count = len(jobs)

    logger.info(f"📢 Preparing to broadcast {job_count} jobs")
    configured_source_count = len(JOB_SOURCES)
    actual_source_count = len({job.get("source", "") for job in jobs})

    header = (
        f"🔥 <b>Tấn ơi, tôi tìm được {job_count} job mới cho bạn nè!</b>\n"
        f"📅 {now} | 🌐 {actual_source_count}/{configured_source_count} nguồn có job mới\n"
    )
    # header = (
    #     f"🔥 <b>Tấn ơi, tôi tìm được {job_count} job mới cho bạn nè!</b>\n"
    #     f"📅 {now} | 🌐 {source_count} nguồn\n"
    # )

    body_lines: list[str] = []

    for idx, item in enumerate(jobs, 1):
        job_title = _clip(item.get("job_title", ""), 120)
        summary = _clip(item.get("summary", ""), 200)
        url = (item.get("url", "") or "").strip()
        source = _clip(item.get("source", ""), 40)
        topic = _clip(item.get("topic", "Other"), 30)

        safe_job_title = _escape(job_title)
        safe_summary = _escape(summary)
        safe_source = _escape(source)
        safe_topic = _escape(topic)
        safe_url = _escape(url)

        body_lines.append(f"\n<b>{idx}. {safe_job_title}</b>")
        body_lines.append(f"- Chủ đề: {safe_topic}")
        body_lines.append(f"- Nguồn: {safe_source}")

        if safe_summary:
            body_lines.append(f"- Tóm tắt: {safe_summary}")

        if safe_url:
            body_lines.append(f"- <a href=\"{safe_url}\">Xem chi tiết</a>")

    full_message = header + "\n".join(body_lines).strip()

    try:
        # Chia tin nhắn dài thành các phần phù hợp với giới hạn kí tự của Tele
        parts = _split_telegram_messages(full_message)

        logger.info(f"✉️ Sending message in {len(parts)} part(s)")

        for part in parts:
            await bot.send_message(
                chat_id=channel_id,
                text=part,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )

        logger.info("✅ Broadcast completed successfully")

    except Exception:
        logger.exception("❌ Error broadcasting jobs to Telegram")
        raise
