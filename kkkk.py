from __future__ import annotations

import json
import asyncio
import logging
from datetime import datetime, timezone

import feedparser
import httpx
from bs4 import BeautifulSoup, Tag
from playwright.async_api import async_playwright

from core.config import settings
from db.database import get_database
from .sources import JOB_SOURCES
from urllib.parse import urljoin

import os
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


# Các site dùng JS rendering — cần Playwright
PLAYWRIGHT_PARSERS = {"vietnamworks", "careerjet"}


async def summarize_vi(title: str, content: str) -> dict:
    """
    Tóm tắt nội dung job và xác định chủ đề dựa trên rule đơn giản.

    Args:
        title (str): Tiêu đề job
        content (str): Nội dung job

    Returns:
        dict: {
            "summary": str,  # nội dung rút gọn
            "topic": str     # chủ đề (Python, Backend, ...)
        }
    """

    logger.info("⚙️ Running fallback summarization")

    combined_text = f"{title} {content}".lower()

    # ===== Phân loại chủ đề đơn giản =====
    if "python" in combined_text:
        detected_topic = "Python"
    elif "backend" in combined_text:
        detected_topic = "Backend"
    elif "frontend" in combined_text:
        detected_topic = "Frontend"
    elif "react" in combined_text or "vue" in combined_text:
        detected_topic = "Frontend"
    elif "ai" in combined_text or "machine learning" in combined_text:
        detected_topic = "AI/ML"
    elif "data" in combined_text:
        detected_topic = "Data"
    elif "devops" in combined_text or "docker" in combined_text:
        detected_topic = "DevOps"
    elif "mobile" in combined_text:
        detected_topic = "Mobile"
    else:
        detected_topic = "Other"

    # ===== Tóm tắt nội dung =====
    cleaned_content = (content or "").strip()

    if cleaned_content:
        summary_text = cleaned_content[:200]
    else:
        summary_text = title

    return {
        "summary": summary_text,
        "topic": detected_topic
    }


async def fetch_rss(source: dict) -> list[dict]:
    feed = feedparser.parse(source["url"])
    out: list[dict] = []
    for entry in feed.entries[:10]:
        out.append(
            {
                "job_title": entry.get("title", ""),
                "url": entry.get("link", ""),
                "content": entry.get("summary", entry.get("description", "")) or "",
                "source": source["name"],
            }
        )
    return out


def _parse_html_job_listing(html_soup: BeautifulSoup, source_config: dict) -> list[dict]:
    """
    Phân tích (parse) danh sách job từ HTML của từng website tuyển dụng.

    Dựa vào trường `parser` trong source_config để chọn logic parse phù hợp
    với từng website (ITviec, TopCV, VietnamWorks, ...).

    Args:
        html_soup (BeautifulSoup): Đối tượng soup chứa HTML đã parse.
        source_config (dict): Cấu hình nguồn, gồm:
            - name: tên nguồn
            - url: URL trang crawl
            - parser: loại parser tương ứng

    Returns:
        list[dict]: Danh sách job, mỗi phần tử gồm:
            {
                "job_title": str,
                "url": str,
                "content": str,
                "source": str
            }
    """

    job_list: list[dict] = []

    parser_type = source_config.get("parser")
    source_name = source_config.get("name", "")
    base_url = source_config.get("url", "")

    logger.info(
        "Bắt đầu parse HTML | source=%s | parser=%s",
        source_name,
        parser_type,
    )

    # ===================== ITviec =====================
    if parser_type == "itviec":
        job_elements = html_soup.select(
            ".job-card, div[data-search--job-selection-target='jobCard']"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "h3 a, h3.title a, a[href*='/it-jobs/']"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://itviec.com", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== TopCV =====================
    elif parser_type == "topcv":
        job_elements = html_soup.select(
            ".job-item, .job-item-search-result, div[class*='job-item']"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "h3 a, .job-title a, a[href*='/viec-lam/']"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://www.topcv.vn", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== VietnamWorks =====================
    elif parser_type == "vietnamworks":
        job_elements = html_soup.select(
            "div[class*='job'], article, a[href*='/viec-lam/'], a[href*='/job/']"
        )

        processed_urls: set[str] = set()

        for job_element in job_elements:
            link_element: Tag | None

            if job_element.name == "a":
                link_element = job_element
            else:
                link_element = job_element.select_one(
                    "a[href*='/viec-lam/'], a[href*='/job/']"
                )

            if link_element is None:
                continue

            job_title = link_element.get_text(strip=True)
            job_url = urljoin("https://www.vietnamworks.com", link_element.get("href", ""))

            if not job_title or job_url in processed_urls:
                continue

            processed_urls.add(job_url)

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

            if len(job_list) >= 10:
                break

    # ===================== CareerViet =====================
    elif parser_type == "careerviet":
        job_elements = html_soup.select(
            ".job-item, .figcaption, div[class*='job-item']"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "a[href*='/viec-lam/'], h2 a, h3 a"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://careerviet.vn", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== JobsGO =====================
    elif parser_type == "jobsgo":
        job_elements = html_soup.select(
            ".job-item, .job-search-result-item, div[class*='job-item']"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "a[href*='/viec-lam/'], h2 a, h3 a"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://jobsgo.vn", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== Careerjet =====================
    elif parser_type == "careerjet":
        job_elements = html_soup.select(
            "article, .job, .jobclick, div[class*='job']"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "a[href*='/jobad/'], a[href*='/job/'], h2 a, h3 a"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://www.careerjet.vn", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== Indeed =====================
    elif parser_type == "indeed":
        job_elements = html_soup.select(
            ".job_seen_beacon, .jobsearch-SerpJobCard, div[data-jk]"
        )

        for job_element in job_elements[:10]:
            title_element = job_element.select_one(
                "h2.jobTitle a, a.jcs-JobTitle, a[href*='/viewjob']"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)
            job_url = urljoin("https://vn.indeed.com", title_element.get("href", ""))

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })

    # ===================== Unknown =====================
    else:
        logger.warning(
            "Chưa có parser cho source=%s (parser=%s)",
            source_name,
            parser_type,
        )

    logger.info(
        "Hoàn thành parse | source=%s | số job=%s",
        source_name,
        len(job_list),
    )

    return job_list


async def fetch_html_with_playwright(source: dict) -> list[dict]:
    """Dùng Playwright để fetch các site render bằng JavaScript."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        try:
            logger.info("🎭 Playwright fetch | source=%s", source["name"])
            await page.goto(source["url"], wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(3000)  # Chờ JS render xong
            html = await page.content()

            # DEBUG: dump HTML ra file cùng thư mục scraper.py (hoạt động trên cả Windows)
            debug_path = os.path.join(os.path.dirname(__file__), f"debug_{source['parser']}.html")
            with open(debug_path, "w", encoding="utf-8") as f:
                f.write(html)
            logger.info("📄 HTML dumped to %s", debug_path)

            soup = BeautifulSoup(html, "html.parser")
            return _parse_html_job_listing(soup, source)
        except Exception as e:
            logger.exception("Playwright error | source=%s", source["name"])
            return []
        finally:
            await browser.close()


async def fetch_html(source: dict) -> list[dict]:
    # Dùng Playwright cho site JS rendering
    if source.get("parser") in PLAYWRIGHT_PARSERS:
        return await fetch_html_with_playwright(source)

    # Dùng httpx cho các site còn lại
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.get(
                source["url"],
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
                    "Connection": "keep-alive",
                }
            )
            soup = BeautifulSoup(resp.text, "html.parser")
            return _parse_html_job_listing(soup, source)
        except Exception as e:
            logger.error("httpx error | source=%s | error=%s", source["name"], e)
            return []


async def scrape_all() -> list[dict]:
    """
    Thu thập (crawl) tin tuyển dụng từ tất cả các nguồn được cấu hình.

    Quy trình:
    1. Lấy dữ liệu từ từng nguồn (RSS hoặc HTML)
    2. Lọc bỏ các job không hợp lệ hoặc đã tồn tại (dựa vào URL)
    3. Gọi AI để tóm tắt nội dung và phân loại chủ đề
    4. Lưu job mới vào MongoDB
    5. Trả về danh sách job mới để phục vụ broadcast

    Returns:
        list[dict]: Danh sách các job mới được thêm vào database
    """

    database = get_database()
    collected_new_jobs: list[dict] = []

    for source in JOB_SOURCES:
        source_type = source.get("type")

        if source_type == "rss":
            raw_jobs = await fetch_rss(source)
        else:
            raw_jobs = await fetch_html(source)

        for job_item in raw_jobs:
            job_url = job_item.get("url", "")

            # Bỏ qua nếu không có URL
            if not job_url:
                continue

            # Kiểm tra job đã tồn tại chưa
            existing_job = await database.jobs.find_one(
                {"url": job_url},
                {"_id": 1}
            )

            if existing_job:
                continue

            # Gọi AI để tóm tắt và phân loại
            ai_result = await summarize_vi(
                job_item.get("job_title", ""),
                job_item.get("content", "")
            )

            # Giới hạn tốc độ gọi API
            await asyncio.sleep(2)

            job_document = {
                "job_title": job_item.get("job_title", ""),
                "url": job_url,
                "source": job_item.get("source", ""),
                "summary": ai_result["summary"],
                "topic": ai_result["topic"],
                "published_at": datetime.now(timezone.utc),
                "sent_to_channel": False,
            }

            try:
                await database.jobs.insert_one(job_document)
                collected_new_jobs.append(job_document)

            except Exception:
                logger.exception(f"Failed to insert job: {job_url}")
                continue

    return collected_new_jobs