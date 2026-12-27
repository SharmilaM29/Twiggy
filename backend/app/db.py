from __future__ import annotations

import logging
from typing import Any

import mongomock
from motor.motor_asyncio import AsyncIOMotorClient

from .config import settings

logger = logging.getLogger(__name__)


class _AsyncCursor:
    """Thin async wrapper around a synchronous mongomock cursor."""

    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor

    def sort(self, key_or_list: Any, direction: int | None = None) -> "_AsyncCursor":
        if direction is None:
            self._cursor = self._cursor.sort(key_or_list)
        else:
            self._cursor = self._cursor.sort(key_or_list, direction)
        return self

    def limit(self, limit: int) -> "_AsyncCursor":
        self._cursor = self._cursor.limit(limit)
        return self

    def skip(self, skip: int) -> "_AsyncCursor":
        self._cursor = self._cursor.skip(skip)
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return list(self._cursor)
        return list(self._cursor)[:length]


class _AsyncMockCollection:
    """Thin async wrapper around a synchronous mongomock collection."""

    def __init__(self, coll: Any) -> None:
        self._coll = coll

    async def find_one(self, filter: dict[str, Any] | None = None, projection: dict[str, Any] | None = None) -> dict[str, Any] | None:
        return self._coll.find_one(filter or {}, projection)

    def find(self, filter: dict[str, Any] | None = None, projection: dict[str, Any] | None = None) -> _AsyncCursor:
        return _AsyncCursor(self._coll.find(filter or {}, projection))

    async def insert_one(self, document: dict[str, Any]) -> Any:
        return self._coll.insert_one(document)

    async def insert_many(self, documents: list[dict[str, Any]]) -> Any:
        return self._coll.insert_many(documents)

    async def update_one(self, filter: dict[str, Any], update: dict[str, Any], upsert: bool = False) -> Any:
        return self._coll.update_one(filter, update, upsert=upsert)

    async def find_one_and_update(
        self,
        filter: dict[str, Any],
        update: dict[str, Any],
        return_document: Any = None,
        upsert: bool = False,
    ) -> dict[str, Any] | None:
        kwargs: dict[str, Any] = {"upsert": upsert}
        if return_document is not None:
            kwargs["return_document"] = return_document
        return self._coll.find_one_and_update(filter, update, **kwargs)

    async def delete_one(self, filter: dict[str, Any]) -> Any:
        return self._coll.delete_one(filter)

    async def delete_many(self, filter: dict[str, Any]) -> Any:
        return self._coll.delete_many(filter)

    async def count_documents(self, filter: dict[str, Any]) -> int:
        return int(self._coll.count_documents(filter))

    async def create_index(self, keys: Any, **kwargs: Any) -> Any:
        return self._coll.create_index(keys, **kwargs)

    async def replace_one(self, filter: dict[str, Any], replacement: dict[str, Any], upsert: bool = False) -> Any:
        return self._coll.replace_one(filter, replacement, upsert=upsert)


class _AsyncMockDatabase:
    def __init__(self, db: Any) -> None:
        self._db = db

    def __getitem__(self, name: str) -> _AsyncMockCollection:
        return _AsyncMockCollection(self._db[name])

    def __getattr__(self, name: str) -> _AsyncMockCollection:
        return _AsyncMockCollection(self._db[name])


class DatabaseManager:
    def __init__(self) -> None:
        self._client: Any = None
        self._db: Any = None
        self.is_mock: bool = False

    async def connect(self, force_mock: bool = False) -> Any:
        if force_mock or settings.use_in_memory_db or not settings.mongodb_uri.strip():
            if not force_mock and not settings.mongodb_uri.strip():
                logger.warning(
                    "MONGODB_URI is empty; using in-memory mongomock database. "
                    "Set MONGODB_URI in .env for persistent MongoDB Atlas storage."
                )
            self._client = mongomock.MongoClient()
            self._db = _AsyncMockDatabase(self._client[settings.mongodb_db])
            self.is_mock = True
        else:
            self._client = AsyncIOMotorClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=10000,
            )
            self._db = self._client[settings.mongodb_db]
            self.is_mock = False
        await self.ensure_indexes()
        return self._db

    async def ensure_indexes(self) -> None:
        assert self._db is not None
        await self._db["users"].create_index("email", unique=True)
        await self._db["users"].create_index("id", unique=True)
        await self._db["restaurants"].create_index("id", unique=True)
        await self._db["restaurants"].create_index("city")
        await self._db["restaurants"].create_index("cuisine")
        await self._db["dishes"].create_index("id", unique=True)
        await self._db["dishes"].create_index("restaurant_id")
        await self._db["carts"].create_index("user_id", unique=True)
        await self._db["confirmations"].create_index("confirmation_id", unique=True)
        await self._db["confirmations"].create_index("user_id")
        await self._db["orders"].create_index("id", unique=True)
        await self._db["orders"].create_index([("user_id", 1), ("created_at", -1)])
        await self._db["chat_sessions"].create_index([("user_id", 1), ("session_id", 1)], unique=True)

    @property
    def db(self) -> Any:
        if self._db is None:
            raise RuntimeError("Database is not connected yet.")
        return self._db

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None
        self._db = None


db_manager = DatabaseManager()


def get_db() -> Any:
    return db_manager.db
