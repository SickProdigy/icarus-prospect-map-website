# Icarus Live Prospect Map

A dependency-free static webpage for hosting a live Icarus prospect map at a path such as:

```text
https://icarus.sickgaming.net/map/
```

The app polls a JSON data feed and renders players, bases, ore deposits, caves, geysers, and drop ships on a pan/zoom Olympus map. It can run with the included sample feed until your server publishes real data.

## Files

- `index.html` - webpage shell
- `styles.css` - app layout and visual design
- `app.js` - live map renderer and polling logic
- `map-config.json` - endpoint and display configuration
- `sample-map.json` - sample feed showing the expected data format

## Local Preview

From this folder:

```powershell
python -m http.server 4173
```

Open:

```text
http://localhost:4173/map/
```

## Export the Prospect Save

Generate the website feed from the dedicated-server prospect save:

```powershell
python .\tools\export_prospect_map.py
```

By default, this reads:

```text
S:\Documents\prodigy\Coding-Programming\docker-containers2\icarus-server\data\Saved\PlayerData\DedicatedServer\Prospects\SG-Olympus.json
```

And writes:

```text
map\live-map.json
```

The exporter decodes the compressed `ProspectBlob.BinaryBlob`, maps Icarus world coordinates onto the 16x16 Olympus grid, and separates named ore deposit types from other markers.

To keep the page current, run the command on a schedule. For a quick development loop:

```powershell
while ($true) { python .\tools\export_prospect_map.py; Start-Sleep -Seconds 10 }
```

## Live Data Feed

Update `map-config.json` to point at your real feed:

```json
{
  "dataUrl": "live-map.json",
  "pollIntervalMs": 5000,
  "mapImageUrl": "",
  "tileBaseUrl": "tiles/olympus"
}
```

`tileBaseUrl` points at an Olympus tile manifest and tile images. The included `map\tiles\olympus` folder keeps the topographic base local so browsers do not block cross-origin manifest requests. If `tileBaseUrl` is empty, the app falls back to `mapImageUrl`; if both are empty, it uses a generated placeholder background.

The feed should follow the shape in `sample-map.json`.
