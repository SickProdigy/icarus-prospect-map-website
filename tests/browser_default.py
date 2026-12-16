"""Verify the last-played default, automatic following, and preserved explicit prospect links."""
import argparse
import asyncio
import copy
import json
from pathlib import Path
from playwright.async_api import async_playwright


async def check(args):
    async with async_playwright() as playwright:
        options = {'headless': True}
        if args.chromium: options['executable_path'] = args.chromium
        browser = await playwright.chromium.launch(**options)
        page = await browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        base = args.base_url.rstrip('/') + '/'
        await page.goto(base)
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Prometheus & Bob'")
        assert await page.locator('#prospectSelect').input_value() == 'prometheus-bob'
        assert 'Last played' in await page.locator('#prospectSelect option:checked').inner_text()
        assert 'prospect=' not in page.url
        catalog = await page.evaluate("fetch('feeds/prospects.json').then(response => response.json())")
        assert {p['id'] for p in catalog['prospects']} == {'elysium', 'olympus', 'prometheus-bob'}
        feed = await page.evaluate("fetch('feeds/prometheus-bob.json').then(response => response.json())")
        assert feed['map']['id'] == 'prometheus'
        for resource in ['Clay', 'Exotic_Red_Raw']:
            assert await page.evaluate('(type) => window.IcarusIcons.ready.then(() => window.IcarusIcons.resource(type, true, false).authentic)', resource)
        await page.wait_for_load_state('networkidle')
        output = Path(args.screenshots); output.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(output / 'prometheus-default.png'))
        await page.reload()
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Prometheus & Bob'")
        assert 'prospect=' not in page.url
        # Accelerate polling only in this browser. The real server config/catalog is unchanged.
        fixture = copy.deepcopy(catalog)
        requests = [0]
        async def config(route):
            await route.fulfill(content_type='application/json', body=json.dumps({'catalogUrl': 'feeds/prospects.json', 'pollIntervalMs': 5000}))
        async def serve_catalog(route):
            requests[0] += 1
            await route.fulfill(content_type='application/json', body=json.dumps(fixture))
        await page.route('**/map-config.json', config)
        await page.route('**/feeds/prospects.json', serve_catalog)
        await page.goto(base)
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Prometheus & Bob'")
        fixture['activeProspect'] = 'elysium'
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'", timeout=15000)
        assert 'prospect=' not in page.url
        await page.select_option('#prospectSelect', 'olympus')
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'SG-Olympus'")
        assert 'prospect=olympus' in page.url
        fixture['activeProspect'] = 'prometheus-bob'
        before = requests[0]
        for _ in range(24):
            if requests[0] > before: break
            await page.wait_for_timeout(500)
        assert requests[0] > before
        await page.wait_for_timeout(500)
        assert await page.locator('#prospectName').inner_text() == 'SG-Olympus'
        await page.goto(base + '?prospect=elysium')
        await page.wait_for_function("document.getElementById('prospectName').textContent === 'Elysium Try'")
        assert (await page.locator('option[value="prometheus-bob"]').inner_text()).endswith('Last played')
        assert not errors, errors
        print('Browser checks passed: new Prometheus map, all three prospects, default/reload, automatic last-played changes, explicit selection/link preservation and resource artwork; no JS errors')
        await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://localhost:4173/map/')
    parser.add_argument('--chromium')
    parser.add_argument('--screenshots', default='.private')
    asyncio.run(check(parser.parse_args()))
