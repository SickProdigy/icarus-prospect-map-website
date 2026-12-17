# Icarus prospect map

- Keep the primary checkout on `main`, now the remote default. The original `master` history remains preserved remotely.
- Static website files live under `map/`; `tools/` contains the read-only save exporter and Debian Docker publisher. Rebuild `publisher` after changing exporter/worker code. Website changes are published separately to RackNerd; a Git push alone does not deploy either.
- Live hosting uses the established RackNerd access documented by adjacent `sg-website` and `racknerd-hosting-move`. Keep private host addresses, keys, raw saves, runtime configuration and backups in ignored `.private/` or the private operational runbook.
- The dedicated `icarus-map-publisher` SSH key invokes only the root-owned forced receiver. Preserve its restrictions and existing key. It writes only explicitly registered prospect feeds and the catalog, never application files or raw saves.
- `LastProspectName` chooses the current published prospect; it does not prove a prospect is running. Save member flags persist after players leave. Always describe player markers as saved positions and date the source save; never refresh its timestamp merely because an export ran.
- Unknown player positions must be omitted, never invented at the centre. Unknown terrain keys must fail closed; verify coordinate bounds and matching terrain before adding another map.
- Read game saves and settings only through read-only mounts. A stable-copy or decoding failure must retain the last good published snapshot. Never restart the game server or modify its saves merely to update the website.
- The nearest Compose `.env` and `.private/publisher.json` contain the actual engine bind paths. These are server-local files shared with Windows, not a separate checkout or remote Samba mount.

- Resource/map sprites are original ICARUS PNGs served locally under `map/icons/`; their pinned extraction sources and hashes are in `manifest.json`. `map/icons.js` shares cached badges between canvas, legend and tooltips. Preserve aliases such as Silicon→Silica, Exotic_Raw_Uranium→Uranium and Super_Cooled_Ice; verify all published resource types have artwork. Deep notches, cave rims and round node frames carry distinct meanings. Artwork-only changes deploy static files and do not require a publisher rebuild.

- Saves and exported worldX/worldY use centimetres internally. Location displays show only the in-game grid: normal-weight white Grid label, bold yellow cell (for example F10). Do not show X/Y or map-centre explanations in tooltips/cursor readouts. Keep world coordinates for accurate placement and distance tools. Cave naming/difficulty changes were explicitly deferred.

- Feed schema v2 separates finite exotics/uranium from deep ore and ice. Deep-ore negative counters mean unlimited, not depleted. Do not infer material for generic saved voxel rocks; show Unidentified rock and preserve explicit mined-out flags. Deduplicate by opaque actor identity, never proximity.
- Nonempty building grids contain already-world-space instance translations. Aggregate pieces into building-group markers; do not double-transform, count empty grids, claim ownership, or label prebuilt structures as player bases. Tames/player health use saved HP without guessing a maximum; never publish owner/account IDs, inventories or genealogy.
- Weather records are last-saved events filtered by the map's biome prefix (Ely_/Olympus_/Pro_), not live forecasts. Retain the source hash when refreshing the small game weather-label lookup. Never turn elapsed prospect time into a fabricated world clock.
- `map/tools.js` owns grid/resource search, horizontal measurements and per-host/per-prospect localStorage pins. Pins remain browser-only; no server or member-data access is involved. Keep text rendering safe, coordinate bounds checked, and drag gestures distinct from placement clicks.
- Deploy schema changes in order: back up app/feeds/receiver and retain the running publisher image; upgrade the restricted receiver; publish validated v2 feeds with a rebuilt publisher; deploy matching static assets/HTML. Preserve receiver-owned feeds when adjusting asset ownership.

- Prometheus & Bob uses key OpenWorld_Prometheus, map profile prometheus and registered feed ID prometheus-bob. Its local terrain uses Icarus Intel's expanded prometheus2 terrain set so saved markers in the southern sector have a terrain background. LastProspectName selects the Last played default; it is not a live-presence signal. No-query visits follow that default and must not acquire an explicit prospect query until the visitor chooses a map. Explicit links and per-prospect pins remain independent.

- Mount the WindowsServer settings directory read-only at /server-settings and read /server-settings/ServerSettings.ini. Do not bind only the file: the game replaces it atomically, pinning a file mount to stale LastProspectName data.

- Deep-deposit and unidentified-rock resource filters start disabled on each prospect. Preserve manual enablement during polling; All can still enable every layer. Other resource categories retain their existing defaults.

- Keep a small current set of anonymous public UI captures in `docs/screenshots/`, linked from the README. Maintain `manifest.json` with actual capture dates, public approval, one primary image, dimensions and SHA-256. Portfolio imports are separately curated; changing this repo does not refresh the portfolio.
