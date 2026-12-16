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
ALLOWED = {"elysium": "elysium", "olympus": "olympus", "prometheus-bob": "prometheus"}
LAYERS = ("players", "bases", "resources", "deepOreSites", "caves", "drops", "other")
NEW_LAYERS = ("exotics", "uranium", "tames", "landmarks")
POINT_FIELDS = {"id", "x", "y", "worldX", "worldY", "worldZ", "grid", "name", "type", "kind", "rawClass", "health", "healthPoints",
    "color", "status", "remaining", "unlimited", "depleted", "materialKnown", "remainingPercent", "species", "pieceCount", "pieces",
    "recordedDamagedPieces", "minimumRecordedHealth"}


def validate_feed(prospect_id: str, feed: dict) -> None:
    public_fields = set(LAYERS + NEW_LAYERS) | {"schemaVersion", "prospect", "updatedAt", "exportedAt", "map", "weather", "weatherEvents", "worldTime", "summary", "oreTypes", "source", "coverage"}
    if set(feed) - public_fields or set(feed.get("source", {})) - {"lastModified", "prospectKey", "bounds"}:
        raise ValueError("Non-public feed fields")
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
    layers = LAYERS + (NEW_LAYERS if feed.get("schemaVersion", 1) >= 2 else ())
    for layer in layers:
        if not isinstance(feed[layer], list) or len(feed[layer]) > 30000:
            raise ValueError("Invalid layer")
        for point in feed[layer]:
            if set(point) - POINT_FIELDS:
                raise ValueError("Non-public point fields")
            for key in ("worldX", "worldY", "worldZ"):
                if key in point and (type(point[key]) not in (int, float) or not math.isfinite(point[key])):
                    raise ValueError("Invalid world coordinates")
            for key in ("healthPoints", "remaining", "pieceCount", "recordedDamagedPieces"):
                if point.get(key) is not None and (type(point[key]) not in (int, float) or not math.isfinite(point[key]) or point[key] < 0):
                    raise ValueError("Invalid public quantity")
            for key in ("remainingPercent", "minimumRecordedHealth"):
                if point.get(key) is not None and (type(point[key]) not in (int, float) or not math.isfinite(point[key]) or not 0 <= point[key] <= 100):
                    raise ValueError("Invalid percentage")
            for key in ("depleted", "unlimited", "materialKnown"):
                if key in point and not isinstance(point[key], bool):
                    raise ValueError("Invalid public flag")
            for key in ("name", "species", "type", "kind", "status"):
                if key in point and (not isinstance(point[key], str) or len(point[key]) > 200):
                    raise ValueError("Invalid public label")
            if "pieces" in point and (not isinstance(point["pieces"], dict) or len(point["pieces"]) > 500 or
                                      any(not isinstance(key, str) or len(key) > 120 or type(value) is not int or value < 0 for key, value in point["pieces"].items())):
                raise ValueError("Invalid building summary")
            if not all(isinstance(point.get(k), (int, float)) and math.isfinite(point[k]) for k in ("x", "y")):
                raise ValueError("Invalid coordinates")

    events = feed.get("weatherEvents", [])
    if not isinstance(events, list) or len(events) > 100:
        raise ValueError("Invalid weather records")
    for event in events:
        if set(event) - {"event", "region", "tier", "elapsedSeconds"}:
            raise ValueError("Non-public weather fields")
        if any(not isinstance(event.get(key), str) or len(event[key]) > 200 for key in ("event", "region")):
            raise ValueError("Invalid weather label")
        for key in ("tier", "elapsedSeconds"):
            if event.get(key) is not None and (type(event[key]) not in (int, float) or not math.isfinite(event[key]) or event[key] < 0):
                raise ValueError("Invalid weather value")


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
