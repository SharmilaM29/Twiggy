from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .config import DATA_DIR

logger = logging.getLogger(__name__)


async def seed_database(db: Any, data_dir: Path = DATA_DIR) -> dict[str, int]:
    """Idempotently seed restaurants and dishes, preserving exact dataset IDs."""
    restaurants_path = data_dir / "restaurants.json"
    dishes_path = data_dir / "dishes.json"

    restaurants: list[dict[str, Any]] = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes: list[dict[str, Any]] = json.loads(dishes_path.read_text(encoding="utf-8"))

    r_existing = await db["restaurants"].count_documents({})
    d_existing = await db["dishes"].count_documents({})

    if r_existing == len(restaurants) and d_existing == len(dishes):
        logger.info("Database already seeded (%d restaurants, %d dishes).", r_existing, d_existing)
        return {"restaurants": r_existing, "dishes": d_existing, "seeded": 0}

    r_docs = [
        {
            "id": str(r["id"]),
            "name": str(r["name"]),
            "city": str(r["city"]),
            "cuisine": str(r["cuisine"]),
            "description": str(r["description"]),
            "lat": float(r["lat"]),
            "lng": float(r["lng"]),
            "rating": float(r["rating"]),
            "open_hours": str(r["open_hours"]),
            "is_open": bool(r["is_open"]),
            "price_band": int(r["price_band"]),
        }
        for r in restaurants
    ]
    d_docs = [
        {
            "id": str(d["id"]),
            "restaurant_id": str(d["restaurant_id"]),
            "name": str(d["name"]),
            "veg_type": str(d["veg_type"]),
            "jain_friendly": bool(d["jain_friendly"]),
            "spice_level": int(d["spice_level"]),
            "allergens": [str(a).lower().strip() for a in d.get("allergens", [])],
            "price": int(round(float(d["price"]))),
            "prep_minutes": int(d["prep_minutes"]),
            "rating": float(d["rating"]),
        }
        for d in dishes
    ]

    if r_existing == 0:
        await db["restaurants"].insert_many(r_docs)
    else:
        for doc in r_docs:
            await db["restaurants"].replace_one({"id": doc["id"]}, doc, upsert=True)

    if d_existing == 0:
        await db["dishes"].insert_many(d_docs)
    else:
        for doc in d_docs:
            await db["dishes"].replace_one({"id": doc["id"]}, doc, upsert=True)

    r_count = await db["restaurants"].count_documents({})
    d_count = await db["dishes"].count_documents({})
    logger.info("Seeded database: %d restaurants, %d dishes.", r_count, d_count)
    return {"restaurants": r_count, "dishes": d_count, "seeded": 1}
