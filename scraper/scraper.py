from __future__ import annotations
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


logger = logging.getLogger(__name__)

# Các site dùng JS rendering — cần Playwright
PLAYWRIGHT_PARSERS = {"vietnamworks", "careerjet", "itviec"}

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
            ".job-card[data-search--job-selection-job-slug-value]"
        )

        for job_element in job_elements[:20]:
            title_element = job_element.select_one(
                "[data-search--job-selection-target='jobTitle']"
            )

            if title_element is None:
                continue

            job_title = title_element.get_text(strip=True)

            job_slug = job_element.get(
                "data-search--job-selection-job-slug-value",
                ""
            ).strip()

            if not job_title or not job_slug:
                continue

            job_url = urljoin(
                "https://itviec.com",
                f"/it-jobs/{job_slug}"
            )

            job_list.append({
                "job_title": job_title,
                "url": job_url,
                "content": job_title,
                "source": source_name,
            })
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
            await page.wait_for_timeout(3000)
            html = await page.content()
            soup = BeautifulSoup(html, "html.parser")
            return _parse_html_job_listing(soup, source)
        except Exception as e:
            logger.exception("Playwright error | source=%s", source["name"])
            return []
        finally:
            await browser.close()


async def fetch_html(source: dict) -> list[dict]:
    """
        Fetch HTML từ một source và parse ra danh sách job.

        - Nếu source cần JS rendering → dùng Playwright
        - Ngược lại → dùng httpx + BeautifulSoup

        Args:
            source (dict): config nguồn (name, url, parser)

        Returns:
            list[dict]: danh sách job đã parse (có thể rỗng nếu lỗi)
    """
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


def is_python_backend(job: dict) -> bool:
    """
    Return True nếu job có chứa "backend" (hoặc "back-end") và "python"
    trong title hoặc content.
    """
    text = (
        job.get("job_title", "") + " " +
        job.get("content", "")
    ).lower()

    return (
        ("backend" in text or "back-end" in text)
        and "python" in text
    )


async def scrape_all() -> list[dict]:
    """
    Thu thập (crawl) tin tuyển dụng từ tất cả các nguồn được cấu hình.

    Quy trình:
    1. Lấy dữ liệu từ từng nguồn
    2. Lọc bỏ các job không hợp lệ hoặc đã tồn tại (dựa vào URL)
    3. Gom các job mới và gọi AI để tóm tắt hàng loạt
    4. Lưu job mới vào MongoDB
    5. Trả về danh sách job mới để phục vụ broadcast

    Returns:
        list[dict]: Danh sách các job mới được thêm vào database
    """

    database = get_database()
    new_job_candidates: list[dict] = []

    # 1. Thu thập tất cả các job tiềm năng từ các nguồn
    for source in JOB_SOURCES:
        try:
            raw_jobs = await fetch_html(source)
        except Exception:
            raw_jobs = []

        for job_item in raw_jobs:
            job_url = job_item.get("url", "")

            # Bỏ qua nếu không có URL
            if not job_url:
                continue

            if not is_python_backend(job_item):
                continue

            # Kiểm tra job đã tồn tại chưa
            existing_job = await database.jobs.find_one(
                {"url": job_url},
                {"_id": 1}
            )

            if existing_job:
                continue

            # Thêm vào danh sách chờ xử lý AI
            new_job_candidates.append(job_item)

    if not new_job_candidates:
        return []

    # 3. Lưu vào database
    collected_new_jobs: list[dict] = []
    for job in new_job_candidates:
        job_document = {
            "job_title": job.get("job_title", ""),
            "url": job.get("url", ""),
            "source": job.get("source", ""),
            "published_at": datetime.now(timezone.utc),
            "sent_to_channel": False,
        }

        try:
            await database.jobs.insert_one(job_document)
            collected_new_jobs.append(job_document)
        except Exception:
            logger.exception(f"Failed to insert job: {job['url']}")
            continue

    return collected_new_jobs