from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure backend root is importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["USE_IN_MEMORY_DB"] = "true"
os.environ["JWT_SECRET"] = "test-jwt-secret-key-for-pytest-only-123456"

from app.db import db_manager  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest_asyncio.fixture()
async def test_db():
    # Connect and seed the immutable catalogue once; clear mutable collections per test
    if db_manager._db is None:
        db = await db_manager.connect(force_mock=True)
        await seed_database(db)
    else:
        db = db_manager.db
    for coll_name in ("users", "carts", "confirmations", "orders", "chat_sessions"):
        await db[coll_name].delete_many({})
    yield db


@pytest_asyncio.fixture()
async def client(test_db):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
