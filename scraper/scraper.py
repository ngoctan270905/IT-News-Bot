from __future__ import annotations

import json
import asyncio

from datetime import datetime, timezone

import feedparser
import httpx
from bs4 import BeautifulSoup

from core.config import settings
from db.database import get_database
from .sources import IT_SOURCES

try:
    from google import genai  # type: ignore
except Exception:  # pragma: no cover
    genai = None


async def summarize_vi(title: str, content: str) -> dict:
    """Trả về dict: {"summary": "...", "topic": "..."}"""
    default = {"summary": title, "topic": "General IT"}
    if not settings.GEMINI_API_KEY or genai is None:
        return default
    
    try:
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        
        prompt = (
            "Phân tích bài viết IT sau. Trả về kết quả dưới định dạng JSON duy nhất, không có markdown block, "
            "với hai trường: 'summary' (tóm tắt 2 câu tiếng Việt ngắn gọn) và 'topic' "
            "(chọn một trong các nhãn: AI, Dev Tools, Security, Web Dev, Mobile Dev, Cloud, Big Data, Blockchain, General IT).\n\n"
            f"Tiêu đề: {title}\n\nNội dung: {content[:1500]}"
        )
        
        # Thư viện genai mới hỗ trợ sync tốt hơn, dùng asyncio.to_thread để không block loop
        response = await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt
        )
        
        text = response.text.strip()
        # Loại bỏ markdown code blocks nếu có
        if text.startswith("```json"):
            text = text.replace("```json", "").replace("```", "").strip()
        
        data = json.loads(text)
        return {
            "summary": data.get("summary", title),
            "topic": data.get("topic", "General IT")
        }
    except Exception as e:
        print(f"Error summarizing with Gemini: {e}")
        return default


async def fetch_rss(source: dict) -> list[dict]:
    feed = feedparser.parse(source["url"])
    out: list[dict] = []
    for entry in feed.entries[:10]:
        out.append(
            {
                "title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "content": entry.get("summary", entry.get("description", "")) or "",
                "source": source["name"],
            }
        )
    return out


async def fetch_html(source: dict) -> list[dict]:
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.get(
                source["url"],
                headers={"User-Agent": "Mozilla/5.0 (compatible; telegram-it-bot/1.0)"},
            )
            soup = BeautifulSoup(resp.text, "html.parser")
            items = soup.select(source["selector"])
            out: list[dict] = []
            for item in items[:10]:
                title_el = item.select_one(source.get("title_sel", "a"))
                if not title_el:
                    continue
                href = title_el.get("href", "")
                url = source.get("link_prefix", "") + href
                out.append(
                    {
                        "title": title_el.get_text(strip=True),
                        "url": url,
                        "content": "",
                        "source": source["name"],
                    }
                )
            return out
        except Exception as e:
            print(f"Error fetching {source['name']}: {e}")
            return []


async def scrape_all() -> list[dict]:
    """
    Crawl tất cả nguồn, (optional) AI summarize, lưu MongoDB.
    Trả về danh sách article mới (dict) để broadcast.
    """
    db = get_database()
    new_articles: list[dict] = []

    for source in IT_SOURCES:
        raw = await (fetch_rss(source) if source["type"] == "rss" else fetch_html(source))

        for item in raw:
            url = item.get("url", "")
            if not url:
                continue

            exists = await db.articles.find_one({"url": url}, {"_id": 1})
            if exists:
                continue

            ai_result = await summarize_vi(item.get("title", ""), item.get("content", ""))
            # Thêm sleep nhỏ để tránh rate limit của Gemini
            await asyncio.sleep(2)
            
            doc = {
                "title": item.get("title", ""),
                "url": url,
                "source": item.get("source", ""),
                "summary": ai_result["summary"],
                "topic": ai_result["topic"],
                "published_at": datetime.now(timezone.utc),
                "sent_to_channel": False,
            }
            try:
                await db.articles.insert_one(doc)
                new_articles.append(doc)
            except Exception:
                # unique index race / transient
                continue

    return new_articles
