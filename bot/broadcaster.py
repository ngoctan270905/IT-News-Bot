from __future__ import annotations
from datetime import datetime
import html
from telegram import Bot
from core.config import settings
from scraper.sources import IT_SOURCES

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)


def _clip(text: str, max_len: int) -> str:
    t = (text or "").strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 1].rstrip() + "…"

def _escape(text: str) -> str:
    return html.escape((text or "").strip(), quote=True)

def _split_telegram_messages(text: str, limit: int = 3900) -> list[str]:
    """
    Telegram hard limit is 4096 chars. Keep a safety margin.
    Split by lines to preserve formatting.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return [text]

    parts: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for line in text.splitlines(True):  # keep line breaks
        if cur_len + len(line) > limit and cur:
            parts.append("".join(cur).rstrip())
            cur = []
            cur_len = 0
        cur.append(line)
        cur_len += len(line)
    if cur:
        parts.append("".join(cur).rstrip())
    return parts


async def broadcast_new_articles(channel_id: str, articles: list[dict]) -> None:
    if not articles:
        return

    now = datetime.now().strftime("%d/%m/%Y")
    source_count = len(IT_SOURCES)
    article_count = len(articles)

    header = (
        f"<b>Tin IT ngày {now}</b>\n"
        f"- {article_count} bài mới\n"
        f"- {source_count} nguồn tin\n"
    )

    body_lines: list[str] = []
    for idx, item in enumerate(articles, 1):
        title = _clip(item.get("title", ""), 120)
        summary = _clip(item.get("summary", ""), 200)
        url = (item.get("url", "") or "").strip()
        source = _clip(item.get("source", ""), 40)
        topic = _clip(item.get("topic", "General IT"), 30)

        safe_title = _escape(title)
        safe_summary = _escape(summary)
        safe_source = _escape(source)
        safe_topic = _escape(topic)
        safe_url = _escape(url)

        body_lines.append(f"\n<b>{idx}. {safe_title}</b>")
        body_lines.append(f"- Chủ đề: {safe_topic}")
        body_lines.append(f"- Nguồn: {safe_source}")
        if safe_summary:
            body_lines.append(f"- Tóm tắt: {safe_summary}")
        if safe_url:
            body_lines.append(f"- <a href=\"{safe_url}\">Xem bài viết</a>")

    full_message = header + "\n".join(body_lines).strip()

    try:
        for part in _split_telegram_messages(full_message):
            await bot.send_message(
                chat_id=channel_id,
                text=part,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
    except Exception as e:
        print(f"Error broadcasting: {e}")
