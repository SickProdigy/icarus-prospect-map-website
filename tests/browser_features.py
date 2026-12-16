"""End-to-end checks for data layers, navigation, measurement and browser-private pins."""
import argparse
import asyncio
import re
from pathlib import Path
from playwright.async_api import async_playwright


async def check(args):
    async with async_playwright() as playwright:
        options = {'headless': True}
        if args.chromium: options['executable_path'] = args.chromium
        browser = await playwright.chromium.launch(**options)
        context = await browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='en-US')
        page = await context.new_page()
        errors, writes = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: writes.append(request.url) if request.method != 'GET' else None)
        await page.goto(args.base_url.rstrip('/') + '/?prospect=elysium')
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        assert await page.evaluate('window.IcarusIcons.ready') == await page.evaluate("fetch('icons/manifest.json').then(response => response.json()).then(manifest => manifest.assets.length)")
        assert await page.locator('#dropCount').inner_text() == '2'
        assert await page.locator('#structureCount').inner_text() == '1'
        assert await page.locator('#exoticCount').inner_text() == '5'
        assert await page.locator('#uraniumCount').inner_text() == '2'
        assert not await page.locator('input[data-filter="core:landmarks"]').is_checked()
        visible_rocks = int(await page.locator('#resourceCount').inner_text())
        await page.locator('#hideDepleted').uncheck()
        assert int(await page.locator('#resourceCount').inner_text()) > visible_rocks
        await page.locator('#hideDepleted').check()
        await page.locator('#navigationDetails > summary').click()
        await page.locator('#searchQuery').fill('uranium')
        await page.locator('#mapSearch button[type="submit"]').click()
        assert await page.locator('#searchResults button').count() == 2
        assert 'nearest first' in await page.locator('#navigationStatus').inner_text()
        await page.locator('#searchQuery').fill('EDEN')
        await page.locator('#mapSearch button[type="submit"]').click()
        assert await page.locator('#searchResults button').count() >= 3
        await page.locator('#searchResults button').first.click()
        assert await page.locator('input[data-filter="core:landmarks"]').is_checked()
        await page.locator('#searchQuery').fill('H14')
        await page.locator('#mapSearch button[type="submit"]').click()
        assert 'H14 highlighted' in await page.locator('#navigationStatus').inner_text()
        await page.locator('#resetView').click()
        await page.locator('#measureTool').click()
        await page.mouse.click(500, 300)
        await page.mouse.click(552.25, 300)
        message = await page.locator('#navigationStatus').inner_text()
        match = re.search(r'Horizontal distance: ([\d,]+) m', message)
        assert match and 495 <= int(match[1].replace(',', '')) <= 510, message
        await page.locator('#clearMapTools').click()
        await page.locator('#pinTool').click()
        await page.mouse.click(500, 350)
        await page.locator('#pinForm').wait_for(state='visible')
        await page.locator('#pinName').fill('Camp <safe>')
        await page.locator('#pinForm button[type="submit"]').click()
        await page.locator('summary').filter(has_text='Personal pins').click()
        assert await page.locator('#pinList button').first.inner_text() == 'Camp <safe>'
        assert await page.locator('#pinList img, #pinList script').count() == 0
        await page.reload()
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        assert await page.locator('#pinList button').count() == 2
        await page.select_option('#prospectSelect', 'olympus')
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'SG-Olympus'")
        assert await page.locator('#tameCount').inner_text() == '28'
        assert await page.locator('#pinList button').count() == 0
        assert int(await page.locator('#structureCount').inner_text()) > 1
        await page.select_option('#prospectSelect', 'elysium')
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        assert await page.locator('#pinList button').count() == 2
        await page.locator('#resetView').click()
        await page.locator('#pinTool').click()
        await page.mouse.move(500, 350); await page.mouse.down()
        await page.mouse.move(560, 380, steps=5); await page.mouse.up()
        assert not await page.locator('#pinForm').is_visible(), 'Dragging must not create a pin'
        output = Path(args.screenshots); output.mkdir(parents=True, exist_ok=True)
        await page.locator('#clearMapTools').click(); await page.locator('#resetView').click()
        await page.locator('#navigationDetails').evaluate('(element) => { element.open = false; }')
        await page.screenshot(path=str(output / 'map-expansion-desktop.png'))
        await page.set_viewport_size({'width': 390, 'height': 844})
        await page.screenshot(path=str(output / 'map-expansion-mobile.png'))
        assert not errors, errors
        assert not writes, writes
        print('Browser feature checks passed: real layers, depletion, nearest-resource search, grid jump, 504m measurement, persistent isolated pins, escaping, drag safety, desktop/mobile; no server writes or JS errors')
        await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://localhost:4173/map/')
    parser.add_argument('--chromium')
    parser.add_argument('--screenshots', default='.private')
    asyncio.run(check(parser.parse_args()))
