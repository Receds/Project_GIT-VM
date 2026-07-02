"""The reaper — enforces automatic destruction at end_date.

Runs as a background asyncio task. Every interval it finds running requests
whose end_date has passed and tears them down. This is the 'no VM without an
échéance' guarantee, enforced server-side rather than trusting anyone.

Times are compared in the server's local wall-clock, matching the time the
student picked in the form.
"""
import asyncio
from datetime import datetime

from . import db, terraform_runner

CHECK_INTERVAL_SECONDS = 60


def _parse(dt: str) -> datetime:
    d = datetime.fromisoformat(dt)
    # If an older record was stored tz-aware, convert it to local wall-clock
    # and drop the tzinfo so it can be compared with a naive local 'now'.
    if d.tzinfo is not None:
        d = d.astimezone().replace(tzinfo=None)
    return d


async def reaper_loop() -> None:
    while True:
        try:
            now = datetime.now()  # local wall-clock, naive
            for req in db.list_requests_by_status("running"):
                try:
                    if _parse(req["end_date"]) <= now:
                        terraform_runner.destroy_async(req["id"])
                except Exception:
                    continue
        except Exception:
            pass
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
