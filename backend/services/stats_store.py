"""Community stats in a tiny JSON file. Thread-safe and good enough for a hackathon / single server."""

import json
import logging
import threading

from backend.config import STATS_FILE
from backend.rules import ALL_BINS

log = logging.getLogger("binwise.stats")
_lock = threading.Lock()


def _empty() -> dict:
    return {"total_items": 0, "scans": 0, "by_bin": {b: 0 for b in ALL_BINS}}


def _load() -> dict:
    if STATS_FILE.exists():
        try:
            data = json.loads(STATS_FILE.read_text())
            for b in ALL_BINS:
                data.setdefault("by_bin", {}).setdefault(b, 0)
            return data
        except (json.JSONDecodeError, OSError):
            log.warning("Stats file unreadable, starting fresh")
    return _empty()


def get_stats() -> dict:
    with _lock:
        return _load()


def record(bins: list[str]) -> dict:
    with _lock:
        stats = _load()
        valid = [b for b in bins if b in ALL_BINS]
        stats["scans"] += 1
        stats["total_items"] += len(valid)
        for b in valid:
            stats["by_bin"][b] += 1
        STATS_FILE.write_text(json.dumps(stats, indent=2))
        return stats
