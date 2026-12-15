# Changelog

## 1.1.0

- Add selectable Elysium and Olympus prospects with separate local terrain and shareable links.
- Refresh saved player positions and map markers automatically, with source-save dates and stale-save status.
- Publish stable save exports through a restricted Docker/SSH worker; retain the last good feed on failure.
- Select the current prospect from the game's last-selected prospect setting, with a configurable fallback.
- Omit players with missing positions and remove private source paths from public exports.
- Correct world-coordinate registration and fit both desktop and mobile map viewports.
