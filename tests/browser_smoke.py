"""Optional Playwright checks: python tests/browser_smoke.py --base-url http://localhost:4173/map/"""
import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright


async def check(args):
    async with async_playwright() as playwright:
        options = {"headless": True}
        if args.chromium:
            options["executable_path"] = args.chromium
        browser = await playwright.chromium.launch(**options)
        page = await browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(args.base_url.rstrip("/") + "/?prospect=elysium")
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        await page.wait_for_function("document.getElementById('connectionText').textContent !== 'Offline'")
        assert "Saved " in await page.locator("#lastUpdated").inner_text()
        loaded_icons = await page.evaluate("window.IcarusIcons.ready")
        expected_icons = await page.evaluate("fetch('icons/manifest.json').then(response => response.json()).then(manifest => manifest.assets.length)")
        assert loaded_icons == expected_icons, f"Only {loaded_icons}/{expected_icons} game icons loaded"
        assert await page.evaluate("""() => ['Coal', 'Iron', 'Aluminium', 'Exotic_Raw_Uranium', 'Super_Cooled_Ice', 'Silicon'].every(
            type => window.IcarusIcons.resource(type, true, false).authentic)""")
        assert not await page.evaluate("window.IcarusIcons.resource('Unknown future ore', true, false).authentic")
        assert await page.locator("#layerList .resource-icon").count() > 10
        await page.wait_for_function("Array.from(document.querySelectorAll('#layerList .resource-icon')).every(image => image.complete && image.naturalWidth > 0)")
        output = Path(args.screenshots)
        output.mkdir(parents=True, exist_ok=True)
        await page.wait_for_timeout(1000)
        await page.screenshot(path=str(output / "elysium-desktop.png"))
        await page.select_option("#prospectSelect", "olympus")
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'SG-Olympus'")
        assert await page.locator("#connectionText").inner_text() == "Snapshot"
        assert "Saved " in await page.locator("#lastUpdated").inner_text()
        await page.screenshot(path=str(output / "olympus-desktop.png"))

        async def delay(route):
            await asyncio.sleep(1)
            try:
                await route.continue_()
            except Exception:
                pass  # Switching prospects deliberately aborts the older request.

        await page.route("**/feeds/olympus.json", delay)
        await page.select_option("#prospectSelect", "elysium")
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        await page.select_option("#prospectSelect", "olympus")
        await page.select_option("#prospectSelect", "elysium")
        await page.wait_for_timeout(1400)
        assert await page.locator("#prospectName").inner_text() == "Elysium Try"
        assert "prospect=elysium" in page.url
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.wait_for_timeout(200)
        await page.screenshot(path=str(output / "elysium-mobile.png"))
        assert not errors, errors
        print("Browser checks passed: all authentic game icons, fallback, prospect selection, save dates, delayed-response switching, mobile; no JS errors")
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:4173/map/")
    parser.add_argument("--screenshots", default=".private")
    parser.add_argument("--chromium", help="Optional local Chromium executable")
    asyncio.run(check(parser.parse_args()))
