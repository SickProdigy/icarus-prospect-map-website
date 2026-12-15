#!/usr/bin/env python3
"""Forced SSH command. Accept only known map feeds into the designated feeds directory."""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

FEED_DIR = Path("/var/www/clients/client2/web17/web/map/feeds")
MAX_BYTES = 8 * 1024 * 1024
ALLOWED = {"elysium": "elysium", "olympus": "olympus"}
LAYERS = ("players", "bases", "resources", "deepOreSites", "caves", "drops", "other")


def validate_feed(prospect_id: str, feed: dict) -> None:
    if prospect_id not in ALLOWED or feed["map"]["id"] != ALLOWED[prospect_id]:
        raise ValueError("Unknown prospect/terrain")
    if feed["map"]["width"] != 4096 or feed["map"]["height"] != 4096:
        raise ValueError("Unexpected map size")
    if feed["map"]["bounds"] != {"min_x": -403200, "max_x": 403200, "min_y": -403200, "max_y": 403200}:
        raise ValueError("Unexpected coordinate bounds")
    for key in ("updatedAt", "exportedAt"):
        date = datetime.fromisoformat(feed[key])
        if date.tzinfo is None:
            raise ValueError("Timestamp must include a timezone")
    if not isinstance(feed["prospect"], str) or len(feed["prospect"]) > 200:
        raise ValueError("Invalid prospect")
    if "path" in feed.get("source", {}) or "_debug" in feed:
        raise ValueError("Private exporter metadata is not publishable")
    for layer in LAYERS:
        if not isinstance(feed[layer], list) or len(feed[layer]) > 30000:
            raise ValueError("Invalid layer")
        for point in feed[layer]:
            if not all(isinstance(point.get(k), (int, float)) and math.isfinite(point[k]) for k in ("x", "y")):
                raise ValueError("Invalid coordinates")


def validate_catalog(catalog: dict) -> None:
    ids = set()
    for prospect in catalog["prospects"]:
        pid = prospect["id"]
        if pid not in ALLOWED or pid in ids:
            raise ValueError("Invalid prospect list")
        ids.add(pid)
        if prospect["mapId"] != ALLOWED[pid] or prospect["dataUrl"] != f"feeds/{pid}.json" or prospect["tileBaseUrl"] != f"tiles/{ALLOWED[pid]}":
            raise ValueError("Invalid prospect routes")
        if not isinstance(prospect["label"], str) or not 1 <= len(prospect["label"]) <= 100:
            raise ValueError("Invalid prospect label")
    if catalog["activeProspect"] not in ids:
        raise ValueError("Current prospect not in list")


def replace_json(path: Path, value: dict) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".upload-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def receive(payload: dict, directory: Path = FEED_DIR) -> None:
    # Validate the complete envelope before making any published change.
    catalog, feeds = payload["catalog"], payload["feeds"]
    validate_catalog(catalog)
    for pid, feed in feeds.items():
        validate_feed(pid, feed)
    for prospect in catalog["prospects"]:
        pid = prospect["id"]
        if pid not in feeds and not (directory / f"{pid}.json").is_file():
            raise ValueError("Catalog would refer to a missing snapshot")
    for pid, feed in feeds.items():
        replace_json(directory / f"{pid}.json", feed)
    replace_json(directory / "prospects.json", catalog)


def main() -> None:
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Upload too large")
    payload = json.loads(raw, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    receive(payload)
    print("Map snapshots published")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Map publication rejected: " + type(error).__name__, file=sys.stderr)
        raise SystemExit(1)
