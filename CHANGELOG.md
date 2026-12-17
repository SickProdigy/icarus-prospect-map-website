# Changelog

## 1.2.5

- Start unidentified-rock layers hidden alongside deep deposits, retaining manual toggles and All.

## 1.2.4

- Remove the repeated Rock suffix from ordinary-rock tooltips/search results and shorten unknown-material/mining-progress details.

## 1.2.3

- Start deep-deposit layers hidden while retaining individual toggles and All.

## 1.2.2

- Add the Prometheus & Bob prospect, verified Prometheus coordinates and local terrain tiles.
- Mount the settings directory read-only so atomic settings-file replacements cannot leave LastProspectName stale.
- Mark the server's last-played prospect and open it by default; automatic selection follows catalog changes without pinning old prospects in the URL. Explicit prospect links remain selected.

## 1.2.1

- Show only the in-game grid location in tooltips and cursor readouts: white normal-weight Grid label and bold yellow cell.
- Remove coordinate/origin explanations from location displays and avoid clamped grid labels outside the terrain.

## 1.2.0

- Separate exotics/uranium from unlimited deep deposits; include saved rock/mined-out records and hide depleted sites by default.
- Preserve nearby distinct deposits/geysers and exclude ship spawn managers from dropship counts.
- Add nonempty building groups with piece/damage details, saved tames and health, Elysium NPCs and optional landmark layers.
- Show last-saved regional weather with verified game labels and source attribution.
- Add nearest-resource/landmark/animal search, grid highlighting, horizontal distance measurement and browser-private per-prospect pins.
- Validate new public feed fields and retain precise metre-based coordinates and snapshot boundaries.

## 1.1.2

- Display coordinates in labelled metres rather than raw centimetres, with prominent grid references and explanations of map origin, axis directions and 504 m squares.

## 1.1.1

- Use locally served ICARUS resource artwork for coal, metal ores, exotics, uranium, ice and other minerals on the map, legend and hover details.
- Distinguish deep deposits with notched frames, cave sites with white rims, and ordinary nodes with round frames.
- Use game cave, home and dropship symbols; retain readable fallbacks when artwork is missing.

## 1.1.0

- Add selectable Elysium and Olympus prospects with separate local terrain and shareable links.
- Refresh saved player positions and map markers automatically, with source-save dates and stale-save status.
- Publish stable save exports through a restricted Docker/SSH worker; retain the last good feed on failure.
- Select the current prospect from the game's last-selected prospect setting, with a configurable fallback.
- Omit players with missing positions and remove private source paths from public exports.
- Correct world-coordinate registration and fit both desktop and mobile map viewports.
