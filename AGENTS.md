# Icarus prospect map

- Keep the primary checkout on `main`, now the remote default. The original `master` history remains preserved remotely.
- Static website files live under `map/`; `tools/` contains the read-only save exporter and Debian Docker publisher. Rebuild `publisher` after changing exporter/worker code. Website changes are published separately to RackNerd; a Git push alone does not deploy either.
- Live hosting uses the established RackNerd access documented by adjacent `sg-website` and `racknerd-hosting-move`. Keep private host addresses, keys, raw saves, runtime configuration and backups in ignored `.private/` or the private operational runbook.
- The dedicated `icarus-map-publisher` SSH key invokes only the root-owned forced receiver. Preserve its restrictions and existing key. It writes only the two allowed feeds and catalog, never application files or raw saves.
- `LastProspectName` chooses the current published prospect; it does not prove a prospect is running. Save member flags persist after players leave. Always describe player markers as saved positions and date the source save; never refresh its timestamp merely because an export ran.
- Unknown player positions must be omitted, never invented at the centre. Unknown terrain keys must fail closed; verify coordinate bounds and matching terrain before adding another map.
- Read game saves and settings only through read-only mounts. A stable-copy or decoding failure must retain the last good published snapshot. Never restart the game server or modify its saves merely to update the website.
- The nearest Compose `.env` and `.private/publisher.json` contain the actual engine bind paths. These are server-local files shared with Windows, not a separate checkout or remote Samba mount.

- Resource/map sprites are original ICARUS PNGs served locally under `map/icons/`; their pinned extraction sources and hashes are in `manifest.json`. `map/icons.js` shares cached badges between canvas, legend and tooltips. Preserve aliases such as Silicon→Silica, Exotic_Raw_Uranium→Uranium and Super_Cooled_Ice; verify all published resource types have artwork. Deep notches, cave rims and round node frames carry distinct meanings. Artwork-only changes deploy static files and do not require a publisher rebuild.

- Saves and exported worldX/worldY use centimetres. User-facing X/Y values use whole metres from map centre (+X east, +Y south), alongside A–P/1–16 grid references; each cell is 504 m. Convert only the display, preserving the original world-to-map coordinates.
