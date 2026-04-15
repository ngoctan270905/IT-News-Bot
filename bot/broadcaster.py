from __future__ import annotations
from datetime import datetime
import html
from telegram import Bot
from core.config import settings
from scraper.sources import IT_SOURCES

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)


def _get_topic_tag(topic: str) -> str:
    # Trả về tag nền nhạt (giả lập bằng code block hoặc bold)
    return f"<code> {topic.upper()} </code>"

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

    # 1) Header (digest kiểu hiện đại, thoáng + dễ đọc)
    now = datetime.now().strftime("%d/%m/%Y")
    source_count = len(IT_SOURCES)
    article_count = len(articles)
    topic_count = len(set(a.get("topic", "General") for a in articles))

    header = (
        f"🗞️ <b>Tech Digest • {now}</b>\n"
        f"<i>{article_count} bài mới • {source_count} nguồn • {topic_count} chủ đề</i>\n"
        f"────────────────────────\n"
    )

    # 2) Group by Topic
    grouped = {}
    for a in articles:
        topic = a.get("topic", "General IT")
        if topic not in grouped:
            grouped[topic] = []
        grouped[topic].append(a)

    # 3) Build Body
    preferred_order = [
        "AI",
        "Security",
        "Dev Tools",
        "Web Dev",
        "Mobile Dev",
        "Cloud",
        "Big Data",
        "Blockchain",
        "General IT",
    ]
    topics = sorted(grouped.keys(), key=lambda t: preferred_order.index(t) if t in preferred_order else 999)

    body_lines: list[str] = []
    for topic in topics:
        items = grouped[topic]
        body_lines.append(f"\n{_get_topic_tag(_escape(topic))}\n")

        for idx, item in enumerate(items, 1):
            title = _clip(item.get("title", ""), 120)
            summary = _clip(item.get("summary", ""), 200)
            url = (item.get("url", "") or "").strip()
            source = _clip(item.get("source", ""), 40)

            safe_title = _escape(title)
            safe_summary = _escape(summary)
            safe_source = _escape(source)
            safe_url = _escape(url)

            # Layout:
            # 1) Title clickable
            # 2) Summary italic
            # 3) Source as subtle meta
            if safe_url:
                body_lines.append(f"<b>{idx})</b> <a href=\"{safe_url}\">{safe_title}</a>")
            else:
                body_lines.append(f"<b>{idx})</b> {safe_title}")

            if safe_summary:
                body_lines.append(f"<i>{safe_summary}</i>")
            if safe_source:
                body_lines.append(f"<code>{safe_source}</code>")

            body_lines.append("")  # blank line between items

        body_lines.append("────────────────────────")

    footer = "<i>#ITNews #Tech #Programming</i>"

    full_message = header + "\n".join(body_lines).strip() + "\n" + footer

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