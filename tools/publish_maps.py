#!/usr/bin/env python3
"""Export stable prospect snapshots and publish them over a restricted SSH key."""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import logging
import subprocess
import time
from pathlib import Path

from export_prospect_map import make_feed

LOG = logging.getLogger("icarus-map-publisher")


def publish_once(config: dict, previous: dict[str, str]) -> dict[str, str]:
    feeds = {}
    fingerprints = {}
    for prospect in config["prospects"]:
        try:
            feed = make_feed(Path(prospect["source"]))
            if feed["map"]["id"] != prospect["mapId"]:
                raise ValueError("Save terrain does not match configured prospect")
            # Export time changes even when the save does not. Source time and content
            # define freshness; a repeat export must never make an old save look live.
            content = {key: value for key, value in feed.items() if key != "exportedAt"}
            digest = hashlib.sha256(json.dumps(content, sort_keys=True, allow_nan=False).encode()).hexdigest()
            fingerprints[prospect["id"]] = digest
            if previous.get(prospect["id"]) != digest:
                feeds[prospect["id"]] = feed
        except Exception as error:
            LOG.error("%s: export failed (%s); keeping published snapshot", prospect["id"], type(error).__name__)
    active = config["activeProspect"]
    if config.get("serverSettings"):
        try:
            settings = configparser.ConfigParser()
            with open(config["serverSettings"], encoding="utf-8-sig") as stream:
                settings.read_file(stream)
            last = next((settings.get(section, "LastProspectName", fallback="") for section in settings.sections()
                         if settings.has_option(section, "LastProspectName")), "")
            active = next((p["id"] for p in config["prospects"] if Path(p["source"]).stem == last), active)
        except (OSError, configparser.Error):
            LOG.warning("Cannot read last prospect setting; using configured current prospect")
    signature = hashlib.sha256(json.dumps({"active": active, "prospects": [
        {key: p[key] for key in ("id", "label", "mapId")} for p in config["prospects"]
    ]}, sort_keys=True).encode()).hexdigest()
    if not feeds and previous.get("_catalog") == signature:
        return previous
    catalog = {"activeProspect": active, "prospects": [
        {"id": p["id"], "label": p["label"], "mapId": p["mapId"],
         "dataUrl": "feeds/" + p["id"] + ".json", "tileBaseUrl": "tiles/" + p["mapId"]}
        for p in config["prospects"]
    ]}
    payload = json.dumps({"feeds": feeds, "catalog": catalog}, allow_nan=False).encode()
    command = ["ssh", "-T", "-i", config["sshKey"], "-o", "IdentitiesOnly=yes",
               "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "UserKnownHostsFile=" + config["knownHosts"],
               "-o", "ConnectTimeout=15", config["destination"]]
    result = subprocess.run(command, input=payload, capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError("SSH receiver failed; last successful publication retained")
    LOG.info("Published %d updated prospect(s): %s", len(feeds), ", ".join(feeds) or "catalog only")
    return {**previous, **fingerprints, "_catalog": signature}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("/run/config/publisher.json"))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    previous = {}
    while True:
        try:
            # Read on each cycle so changing the current prospect needs no rebuild.
            config = json.loads(args.config.read_text())
            previous = publish_once(config, previous)
        except Exception as error:
            LOG.error("Publication failed (%s); retaining last good feeds", type(error).__name__)
            if args.once:
                raise SystemExit(1)
        if args.once:
            return
        time.sleep(max(10, int(config.get("intervalSeconds", 30))) if "config" in locals() else 30)


if __name__ == "__main__":
    main()
