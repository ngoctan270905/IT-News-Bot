import asyncio
from typing import Optional
from pymongo import AsyncMongoClient
from core.config import settings


class DatabaseManager:
    """
    Quản lý MongoDB client dùng chung cho toàn bộ ứng dụng.
    """

    def __init__(self):
        self.client: Optional[AsyncMongoClient] = None
        self.db_name = settings.DATABASE_NAME


db_manager = DatabaseManager()


async def connect_to_mongo():
    MONGODB_URL = settings.MONGODB_URL

    if not MONGODB_URL:
        raise ValueError("MONGODB_URL is not configured in settings")

    try:
        client = AsyncMongoClient(MONGODB_URL)
        await client.admin.command("ping")
        db_manager.client = client

    except Exception as e:
        raise RuntimeError(f"MongoDB connection failed: {e}")


async def close_mongo_connection():
    """
    Đóng kết nối MongoDB và reset client về None.

    Thường được gọi khi ứng dụng shutdown.
    """
    if db_manager.client:
        await db_manager.client.close()
        db_manager.client = None  # reset về None sau khi close


def get_database():
    """
    Trả về đối tượng database hiện tại.

    Raise RuntimeError nếu chưa kết nối MongoDB.
    """
    if db_manager.client is None:
        raise RuntimeError("Database chưa kết nối")
    return db_manager.client[db_manager.db_name]


async def ensure_indexes() -> None:
    """
    Tạo các index cần thiết cho database.
    """
    db = get_database()
    await db.articles.create_index("url", unique=True)
    await db.articles.create_index([("published_at", -1)])