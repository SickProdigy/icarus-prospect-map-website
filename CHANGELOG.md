# Changelog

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
