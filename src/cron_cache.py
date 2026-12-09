"""Persistent SQLite cache for tracking new KoreaX listings and final EUR price drops."""

import os
import sqlite3
import time
from typing import Any, Optional

from .models import KoreaxCarSummary

DEFAULT_CACHE_DIR = os.environ.get("KOREAX_CACHE_DIR", os.path.expanduser("~/.cache/koreax-mcp"))
DEFAULT_DB_PATH = os.path.join(DEFAULT_CACHE_DIR, "cron_cache.db")


class KoreaxCronCache:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen_cars (
                    job_id TEXT NOT NULL,
                    car_id TEXT NOT NULL,
                    title TEXT,
                    final_price_eur INTEGER,
                    first_seen_at REAL NOT NULL,
                    last_seen_at REAL NOT NULL,
                    PRIMARY KEY (job_id, car_id)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_koreax_seen_job ON seen_cars (job_id)")
            conn.commit()

    def diff_and_update(
        self,
        job_id: str,
        items: list[KoreaxCarSummary],
        auto_mark: bool = True,
    ) -> dict[str, list[dict[str, Any]]]:
        """Return 'new' cars and 'price_changed' cars since the previous run for job_id."""
        if not items:
            return {"new": [], "price_changed": []}

        with self._get_conn() as conn:
            cur = conn.execute(
                "SELECT car_id, final_price_eur FROM seen_cars WHERE job_id = ?",
                (job_id,),
            )
            existing = {row[0]: row[1] for row in cur.fetchall()}

        new_cars: list[dict[str, Any]] = []
        price_changed: list[dict[str, Any]] = []
        now = time.time()
        rows: list[tuple] = []

        for item in items:
            title = f"{item.manufacturer} {item.model} {item.badge}".strip()
            if item.car_id not in existing:
                new_cars.append({"status": "new", "car": item.model_dump()})
            else:
                prev_price = existing[item.car_id]
                if (
                    item.final_price_eur is not None
                    and prev_price is not None
                    and item.final_price_eur != prev_price
                ):
                    price_changed.append(
                        {
                            "status": "price_changed",
                            "previous_final_price_eur": prev_price,
                            "new_final_price_eur": item.final_price_eur,
                            "diff_eur": item.final_price_eur - prev_price,
                            "car": item.model_dump(),
                        }
                    )
            rows.append((job_id, item.car_id, title, item.final_price_eur, now, now))

        if auto_mark and rows:
            with self._get_conn() as conn:
                conn.executemany(
                    """
                    INSERT INTO seen_cars (job_id, car_id, title, final_price_eur, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id, car_id) DO UPDATE SET
                        title = excluded.title,
                        final_price_eur = COALESCE(excluded.final_price_eur, seen_cars.final_price_eur),
                        last_seen_at = excluded.last_seen_at
                    """,
                    rows,
                )
                conn.commit()

        return {"new": new_cars, "price_changed": price_changed}

    def reset_job(self, job_id: str) -> int:
        with self._get_conn() as conn:
            cur = conn.execute("DELETE FROM seen_cars WHERE job_id = ?", (job_id,))
            conn.commit()
            return cur.rowcount

    def get_job_stats(self, job_id: str) -> dict[str, Any]:
        with self._get_conn() as conn:
            cur = conn.execute(
                "SELECT COUNT(*), MIN(first_seen_at), MAX(last_seen_at) FROM seen_cars WHERE job_id = ?",
                (job_id,),
            )
            count, first_seen, last_seen = cur.fetchone()
            return {
                "job_id": job_id,
                "tracked_cars": count or 0,
                "first_seen_timestamp": first_seen,
                "last_seen_timestamp": last_seen,
            }
