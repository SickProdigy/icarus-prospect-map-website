"""Check grid-only location displays against known world positions in an isolated browser feed."""
import argparse
import asyncio
import json
from playwright.async_api import async_playwright


async def check(args):
    async with async_playwright() as playwright:
        options = {"headless": True}
        if args.chromium:
            options["executable_path"] = args.chromium
        browser = await playwright.chromium.launch(**options)
        page = await browser.new_page(viewport={"width": 1440, "height": 1000}, locale="en-US")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        current = {}

        async def serve_fixture(route):
            await route.fulfill(content_type="application/json", body=json.dumps(current))

        await page.route("**/feeds/elysium.json", serve_fixture)
        cases = [(-112300, 98200, "F10", ""), (-15956, 301719, "H14", ""),
                 (0, 0, "I9", "X 0 m · Y 0 m"),
                 (-403200, -403200, "A1", "X -4,032 m · Y -4,032 m"),
                 (403199, 403199, "P16", "X 4,032 m · Y 4,032 m"),
                 (-0.4, -0.4, "H8", "X 0 m · Y 0 m")]
        for world_x, world_y, cell, _old_coordinate_text in cases:
            # Only the network response in this browser is replaced; no real save/feed is modified.
            x = (world_x + 403200) / 806400 * 4096
            y = (world_y + 403200) / 806400 * 4096
            current = {"prospect": "Coordinate check", "updatedAt": "2026-12-16T00:00:00+00:00",
                       "map": {"id": "elysium", "width": 4096, "height": 4096, "cols": 16, "rows": 16,
                               "bounds": {"min_x": -403200, "max_x": 403200, "min_y": -403200, "max_y": 403200}},
                       "summary": {"deepOreSiteTypes": {"Obsidian": 1}},
                       "deepOreSites": [{"type": "Obsidian", "kind": "Cave", "grid": cell,
                                         "x": x, "y": y, "worldX": world_x, "worldY": world_y}],
                       **{key: [] for key in ["players", "bases", "resources", "caves", "drops", "other"]}}
            await page.goto(args.base_url.rstrip("/") + "/?prospect=elysium")
            await page.wait_for_function("document.getElementById('prospectName').textContent === 'Coordinate check'")
            # Fit follows the visible canvas dimensions, not the world-unit display.
            canvas = await page.locator("#mapCanvas").bounding_box()
            available_width, available_height = canvas["width"] - 86 - 372, canvas["height"] - 104 - 16
            extent = min(available_width, available_height) * 0.95
            left = canvas["x"] + 86 + (available_width - extent) / 2
            top = canvas["y"] + 104 + (available_height - extent) / 2
            # Move away first so reloading at the same location still produces pointermove.
            await page.mouse.move(80, 400)
            await page.mouse.move(left + x / 4096 * extent, top + y / 4096 * extent)
            print("Checking grid", cell, flush=True)
            tooltip = page.locator("#mapTooltip")
            await tooltip.wait_for(state="visible")
            content = await tooltip.inner_text()
            assert "Grid " + cell in content, content
            assert "From map centre" not in content and "X " not in content and "Y " not in content, content
            assert await tooltip.locator('.grid-label').inner_text() == 'Grid'
            assert await tooltip.locator('.grid-location').inner_text() == cell
            label = await tooltip.locator('.grid-label').evaluate('(element) => ({color: getComputedStyle(element).color, weight: getComputedStyle(element).fontWeight})')
            location = await tooltip.locator('.grid-location').evaluate('(element) => ({color: getComputedStyle(element).color, weight: getComputedStyle(element).fontWeight})')
            assert label == {'color': 'rgb(255, 255, 255)', 'weight': '400'}, label
            assert location == {'color': 'rgb(240, 197, 80)', 'weight': '800'}, location
            assert await page.locator('#coordReadout .grid-label').inner_text() == 'Grid'
            assert 'X ' not in await page.locator('#coordReadout').inner_text()
            if cell == "F10" and args.screenshot:
                await page.screenshot(path=args.screenshot)
        await page.mouse.move(100, 400)  # Outside the terrain, not under a control.
        assert await page.locator('#coordReadout .grid-location').inner_text() == '—'
        assert not errors, errors
        print("Grid display checks passed: H14, origin, both edges, exact boundary precision, outside map, white regular label and yellow bold location; no JS errors")
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:4173/map/")
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    asyncio.run(check(parser.parse_args()))
