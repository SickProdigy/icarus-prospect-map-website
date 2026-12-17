# SickGaming Icarus Prospect Map

Version `1.2.5`. A static pan/zoom map at `https://icarus.sickgaming.net/map/`, with a prospect selector and a separate Docker publisher that reads dedicated-server saves.

Visitors can choose **Prometheus & Bob**, **Elysium Try**, or the preserved **SG-Olympus** prospect. Each has its own terrain and feed. Share a selection with `?prospect=prometheus-bob`, `?prospect=elysium` or `?prospect=olympus`. The server's last-played prospect opens by default and is marked **Last played**; choosing the archive never replaces the current server's save.

## Screenshots

Captured from the public website on December 17, 2026 (v1.2.5). Player markers show saved positions, not online presence.

![Prometheus prospect overview with saved markers, prospect selection and layer controls](docs/screenshots/overview.png)

Prometheus overview with the prospect selector and configurable map layers.

![Iron deposit search with nearest results, in-game grid locations and original resource icons](docs/screenshots/resource-search.png)

Find nearby resources and jump to a result; selecting a deposit enables its layer.

Public capture metadata, dimensions and checksums are in [the screenshot manifest](docs/screenshots/manifest.json). The primary overview is available for portfolio imports; portfolio previews are curated separately rather than automatically synchronized from this README.

## Saved positions and freshness

Player markers are positions recorded in a save, not proof that those players are online. The game's `IsCurrentlyPlaying` flags can persist while the dedicated server is back at its lobby. Players without a readable saved actor position are omitted instead of being placed at the map centre.

The page displays the **source save timestamp**, including its date. Exporting an unchanged save does not advance it. Current-prospect saves older than three minutes show **Save is old**; archived prospects show **Snapshot**. The browser checks feeds every 30 seconds. Terrain and all player/resource markers come from the selected prospect only.

Opening `/map/` without a `prospect` query follows the last-played default, including later catalog changes. Selecting a prospect explicitly adds its shareable query parameter and preserves that selection across refreshes. Automatic default selection does not pin a stale query parameter into the browser URL.

The publisher uses `ServerSettings.ini`'s `LastProspectName` to identify the current configured prospect among the published list. This is the last selected prospect, not a live server-presence check. If it cannot match a known prospect, it uses `activeProspect` from the publisher configuration. Omit `serverSettings` to select the current prospect manually with `activeProspect`.

## Deployment

The website is static; it does not need a container or access to game saves. On the current ISPConfig host, its document root is `/var/www/clients/client2/web17/web` and the app is under `map/`. Publish `index.html` and the `map/` application files, including all terrain directories. Do not upload `.private/`, raw saves, `.env`, exporter code, or deployment keys into the website.

The publisher runs on the Debian Docker engine alongside the game server. The shared source checkout is already available there; rebuilding its image is what makes code changes available to the worker.

1. Copy `deployment/publisher.example.json` to the ignored `.private/publisher.json`. Set the destination and source save filenames. Keep its key and pinned `known_hosts` in the same private directory.
2. Set these host paths in the ignored `.env`:

   ```dotenv
   ICARUS_PROSPECTS_DIR=/path/to/icarus/data/Saved/PlayerData/DedicatedServer/Prospects
   ICARUS_SETTINGS_DIR=/path/to/icarus/data/Saved/Config/WindowsServer
   ICARUS_PUBLISHER_CONFIG_DIR=/path/to/icarus-prospect-map-website/.private
   ```

3. Install `deployment/receive_maps.py` as root-owned `/usr/local/lib/icarus-map-receiver.py` on the web server. Create a dedicated `icarus-map-publisher` account and a writable `map/feeds/` directory owned by that account. The receiver's `FEED_DIR` must match this directory. Its allowlist intentionally contains `elysium`, `olympus` and `prometheus-bob`.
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

The container mounts saves and the settings directory **read-only** (the whole directory keeps replacements of `ServerSettings.ini` visible), runs as a non-root user, and has no Docker socket. The SSH identity can invoke only the receiver, with forwarding disabled; it cannot open a general shell or write website application files. The receiver accepts bounded, validated feeds for its registered prospects and atomically replaces each JSON file. It publishes the catalog after the feeds, so it cannot advertise a missing feed.

## Export safety

The exporter reads a temporary in-memory copy and checks file identity, nanosecond modification time and size before and after copying. It retries a changing file, then validates JSON, base64, zlib and Unreal actor properties. It rejects unsupported terrain and unreadable actor state. The publisher leaves the last successful feed in place after copy, parse, transfer or receiver-validation failures, retries on its next cycle, and skips unchanged exports.

No player-free maintenance window is required to attempt exports. New positions still depend on the game completing saves. A successful live-feed read is not a test of player movement during an occupied session.

Public feeds omit source filesystem paths, account IDs and character-slot identifiers. Prometheus uses the expanded locally cached terrain set so the southern sector is drawn beneath saved markers. All three terrain profiles use a 16×16 grid over world coordinates `-403200…403200` centimetres on each axis. Terrain is served locally; browsers do not hotlink map tiles. Elysium's registration was checked against exported cave entrances and Icarus Intel's map coordinates.

## Saved data layers

The schema-v2 feed separates ordinary saved rocks, deep deposits, exotics, uranium, building groups, tames/mounts, landmarks, caves, actual dropships and geysers. Deep-deposit and unidentified-rock layers start hidden and can be enabled individually or with All. The map defaults to hiding depleted sites; resource filter counts show **visible / saved**. Toggle **Hide depleted sites** to inspect mined-out rocks or exhausted finite deposits.

- Finite exotic/uranium deposits expose saved remaining quantities. Negative deep-ore counters are represented as unlimited, never negative stock. Super-cooled ice belongs to deep deposits. Materials absent from a rock record are labelled **Unidentified rock**, with a generic game rock symbol. Saved rock records are not a complete survey of every untouched rock on the terrain.
- Deposit deduplication uses opaque actor identity, not rounded positions. Nearby distinct deposits/geysers survive independently. Dropship spawn managers are excluded from ship counts.
- Building groups come from nonempty `BuildingGridRecord` entries. Their marker is the centroid of saved building pieces, with piece types/counts and explicitly recorded damage. Instance translations are already world-space. An empty grid is not a base; a group is not an ownership claim. Prebuilt structures are landmarks.
- Tames expose saved name, species, position and raw health points. Owner/account IDs, genealogy and inventories are omitted. Species use game map sprites where verified, otherwise a generic paw badge. Saved player health also uses raw HP instead of assuming one universal maximum.
- Landmark/NPC markers include prebuilt structures, mission passage actors, boss-den entrances and Elysium NPCs. This layer starts hidden to limit clutter. Passage markers do not assert that a door is locked/open or a mission completed.
- Saved weather events are filtered to the selected map's biome groups and labelled from the installed game's `D_WeatherEvents` table. They describe last-recorded regional events, not a live forecast. Display-name provenance is recorded in `tools/weather_labels.source.json`. No clock is fabricated from elapsed prospect time.

The receiver validates the new layers, quantities, building summaries and weather fields; unknown point fields are rejected to keep internal recorder data out of public feeds. Upgrade the receiver before publishing schema-v2 exports. Rebuild the publisher after exporter/label changes. The old single-feed shape remains readable during deployment.

## Find and navigate

Open **Find & navigate** to search a grid reference (for example `H14`), resource, saved animal name or landmark. Grid queries highlight the square. Other queries show the nearest twelve matching saved markers, sorted by horizontal distance from the map centre, a saved player position, or a personal pin. Selecting a result enables its layer and centres the map on it. Depletion filtering applies to search results too.

The **↔** toolbar tool measures two clicked map positions. Distances use the map's world extent in metres and are straight-line horizontal distances, not walking routes or elevation-aware travel estimates. **Clear measurement / highlight** removes temporary overlays.

The **⚑** toolbar tool places a personal pin: click the map, name it and choose **Save pin**. Pins persist in this browser's local storage, separately for each prospect and hostname; they are never uploaded or shared. Up to 100 pins per prospect are supported. They can be used as distance/search origins and removed individually. If browser storage is unavailable, pins remain only for the current visit. Dragging the map does not place a pin.

## Grid and coordinates

Locations use the in-game A–P / 1–16 grid. Tooltips and the cursor readout show a white, normal-weight **Grid** label and a bold yellow location such as **F10**. World coordinates and map-centre explanations are omitted from location displays. Pointer positions outside the terrain show an em dash rather than a clamped edge square. Saves retain original world coordinates internally for marker placement and horizontal distance calculations.

## Resource and map icons

Resource markers use the original transparent ICARUS item artwork. The supported minerals/resource types are served locally from `map/icons/resources/`; caves, structures, dropships and landmark categories use game map symbols under `map/icons/map/`; verified animal symbols live under `map/icons/animals/`. The source URLs are pinned to extraction commits, with SHA256 hashes and dimensions recorded in `map/icons/manifest.json`. Artwork remains © RocketWerkz; the community extraction sources are credited there.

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
node --check map/tools.js
node --check map/icons.js
node --check map/app.js
```

With Playwright and Chromium installed in a development environment, run `python3 tests/browser_smoke.py --base-url http://localhost:4173/map/` for selection, delayed-response switching and mobile checks. `tests/browser_features.py` additionally verifies schema-v2 data layers, depletion filtering, resource search, grid highlighting, measurement and browser-private pin persistence/isolation; screenshots go to ignored `.private/`.

Open `http://localhost:4173/map/`. The website requires generated feeds; the included `sample-map.json` remains a format example, not a substitute for real prospect data.

Terrain credit: [Icarus Intel](https://www.icarusintel.com/) and ICARUS / RocketWerkz. Elysium tiles are the locally cached `elysium2` terrain set. This is an unofficial community map.
