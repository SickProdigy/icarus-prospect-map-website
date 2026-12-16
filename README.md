# SickGaming Icarus Prospect Map

Version `1.1.2`. A static pan/zoom map at `https://icarus.sickgaming.net/map/`, with a prospect selector and a separate Docker publisher that reads dedicated-server saves.

Visitors can choose **Elysium Try** or the preserved **SG-Olympus** prospect. Each has its own terrain and feed. Share a selection with `?prospect=elysium` or `?prospect=olympus`. The current prospect opens by default; choosing the archive never replaces the current server's save.

## Saved positions and freshness

Player markers are positions recorded in a save, not proof that those players are online. The game's `IsCurrentlyPlaying` flags can persist while the dedicated server is back at its lobby. Players without a readable saved actor position are omitted instead of being placed at the map centre.

The page displays the **source save timestamp**, including its date. Exporting an unchanged save does not advance it. Current-prospect saves older than three minutes show **Save is old**; archived prospects show **Snapshot**. The browser checks feeds every 30 seconds. Terrain and all player/resource markers come from the selected prospect only.

The publisher uses `ServerSettings.ini`'s `LastProspectName` to identify the current configured prospect among the published list. This is the last selected prospect, not a live server-presence check. If it cannot match a known prospect, it uses `activeProspect` from the publisher configuration. Omit `serverSettings` to select the current prospect manually with `activeProspect`.

## Deployment

The website is static; it does not need a container or access to game saves. On the current ISPConfig host, its document root is `/var/www/clients/client2/web17/web` and the app is under `map/`. Publish `index.html` and the `map/` application files, including both terrain directories. Do not upload `.private/`, raw saves, `.env`, exporter code, or deployment keys into the website.

The publisher runs on the Debian Docker engine alongside the game server. The shared source checkout is already available there; rebuilding its image is what makes code changes available to the worker.

1. Copy `deployment/publisher.example.json` to the ignored `.private/publisher.json`. Set the destination and source save filenames. Keep its key and pinned `known_hosts` in the same private directory.
2. Set these host paths in the ignored `.env`:

   ```dotenv
   ICARUS_PROSPECTS_DIR=/path/to/icarus/data/Saved/PlayerData/DedicatedServer/Prospects
   ICARUS_SETTINGS_FILE=/path/to/icarus/data/Saved/Config/WindowsServer/ServerSettings.ini
   ICARUS_PUBLISHER_CONFIG_DIR=/path/to/icarus-prospect-map-website/.private
   ```

3. Install `deployment/receive_maps.py` as root-owned `/usr/local/lib/icarus-map-receiver.py` on the web server. Create a dedicated `icarus-map-publisher` account and a writable `map/feeds/` directory owned by that account. The receiver's `FEED_DIR` must match this directory. Its allowlist intentionally contains only `elysium` and `olympus`.
4. Authorize only the dedicated publisher public key, with this forced command:

   ```text
   restrict,command="/usr/bin/python3 /usr/local/lib/icarus-map-receiver.py" ssh-ed25519 PUBLIC_KEY icarus-map-publisher
   ```

5. Build, verify a publication, and start the worker:

   ```sh
   docker compose build publisher
   docker compose run --rm publisher --once
   docker compose up -d --no-build publisher
   docker compose logs --tail 30 publisher
   ```

The existing deployment is configured with its own ignored files. Do not regenerate its active key during routine updates. Change the source filenames/current prospect in `.private/publisher.json`; the worker rereads it every cycle. Keep IDs, maps and receiver allowlists consistent when adding support for more terrains.

The container mounts saves and settings **read-only**, runs as a non-root user, and has no Docker socket. The SSH identity can invoke only the receiver, with forwarding disabled; it cannot open a general shell or write website application files. The receiver accepts bounded, validated feeds for its two allowed prospects and atomically replaces each JSON file. It publishes the catalog after the feeds, so it cannot advertise a missing feed.

## Export safety

The exporter reads a temporary in-memory copy and checks file identity, nanosecond modification time and size before and after copying. It retries a changing file, then validates JSON, base64, zlib and Unreal actor properties. It rejects unsupported terrain and unreadable actor state. The publisher leaves the last successful feed in place after copy, parse, transfer or receiver-validation failures, retries on its next cycle, and skips unchanged exports.

No player-free maintenance window is required to attempt exports. New positions still depend on the game completing saves. A successful live-feed read is not a test of player movement during an occupied session.

Public feeds omit source filesystem paths, account IDs and character-slot identifiers. Both terrain profiles use a 16×16 grid over world coordinates `-403200…403200` centimetres on each axis. Terrain is served locally; browsers do not hotlink map tiles. Elysium's registration was checked against exported cave entrances and Icarus Intel's map coordinates.

## Grid and coordinates

The grid is A–P by 1–16. Each square is 504 × 504 metres. Tooltip and cursor X/Y values are metres from the map centre: positive X is east, positive Y is south. Saves store centimetres; the display divides by 100 and rounds to whole metres. For example raw `(-15956, 301719)` is in H14 and displays approximately `X -160 m · Y 3,017 m`. The world-to-map transform and marker positions remain in their original precision.

## Resource and map icons

Resource markers use the original transparent ICARUS item artwork. All 18 supported minerals/resource types are served locally from `map/icons/resources/`; caves, structures and dropships use game map symbols under `map/icons/map/`. The source URLs are pinned to extraction commits, with SHA256 hashes and dimensions recorded in `map/icons/manifest.json`. Artwork remains © RocketWerkz; the community extraction sources are credited there.

The map, layer list and hover details share the same cached icon badges. Notched frames distinguish deep deposits, white rims identify cave sites, and round frames identify ordinary resource nodes. Markers scale with map zoom and enlarge on hover. Transparent margins are cropped only in the renderer; the checked-in game PNGs remain unchanged. Unavailable/unknown artwork falls back to a labelled badge.

`map/icons.js` owns resource aliases, icon loading and badge generation. Add any future resource asset and alias there, retain its provenance in the manifest, and verify both the map and legend. Serve icons before deploying a page that references them. This is a static website change; the exporter/publisher image does not need rebuilding for artwork changes.

## Local preview and checks

Generate feeds from explicit saves:

```sh
python3 tools/export_prospect_map.py --source "/path/Elysium Try.json" --output map/feeds/elysium.json
python3 tools/export_prospect_map.py --source "/path/SG-Olympus.json" --output map/feeds/olympus.json
```

`map/feeds/prospects.json` uses the catalog shape emitted by `tools/publish_maps.py`: `activeProspect`, and a `prospects` array with `id`, `label`, `mapId`, `dataUrl`, `tileBaseUrl`. Production creates this through the receiver. The older single-feed `map-config.json` format (`dataUrl`, `mode`, `tileBaseUrl`) remains supported.

```sh
python3 -m http.server 4173
python3 -m unittest discover -s tests -v
node --check map/icons.js
node --check map/app.js
```

With Playwright and Chromium installed in a development environment, run `python3 tests/browser_smoke.py --base-url http://localhost:4173/map/` for selection, delayed-response switching and mobile checks; screenshots go to ignored `.private/`.

Open `http://localhost:4173/map/`. The website requires generated feeds; the included `sample-map.json` remains a format example, not a substitute for real prospect data.

Terrain credit: [Icarus Intel](https://www.icarusintel.com/) and ICARUS / RocketWerkz. Elysium tiles are the locally cached `elysium2` terrain set. This is an unofficial community map.
