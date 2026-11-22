"""Responsive UI checks against live local inventory, with isolated photo states."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

base = os.getenv('INVENTORY_URL', 'http://127.0.0.1:8000')
out = Path(os.getenv('SCREENSHOT_DIR', '/tmp/design-review'))
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1440, 'height': 1040}, device_scale_factor=1)
    errors, images = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: images.append(r.url) if r.resource_type == 'image' and '/static/brand/' not in r.url else None)
    page.goto(base)
    expect(page.locator('.brand-logo')).to_be_visible()
    page.wait_for_function("document.querySelector('.brand-logo').naturalWidth > 0")
    expect(page.locator('#results article')).to_have_count(12)
    expect(page.locator('#results')).to_have_attribute('aria-busy', 'false')
    page.wait_for_function("[...document.querySelectorAll('.lot-photo img')].some(img => img.complete && img.naturalWidth > 0)", timeout=25000)
    displayed = set(page.locator('.lot-photo img').evaluate_all('(els) => els.map(el => el.dataset.src)'))
    assert images and set(images).issubset(displayed), 'Requested a photo outside displayed results'
    assert all('inventoryv2.copart.io' not in url for url in images), 'Gallery API was requested as an image'
    assert page.locator('.lot-photo img').evaluate_all('(els) => els.every(el => el.loading === "lazy")')
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    initial_image_count = len(images)
    page.evaluate('window.designMarker = 123')
    page.locator('input[data-filter=state]').fill('OR')
    page.locator('input[data-filter=state]').press('Tab')
    expect(page.locator('#active-filters')).to_contain_text('State: OR')
    assert page.evaluate('window.designMarker') == 123
    page.wait_for_function("[...document.querySelectorAll('.lot-photo img')].some(img => img.complete && img.naturalWidth > 0)")
    page.evaluate('window.scrollTo(0, 0); document.activeElement.blur()')
    page.screenshot(path=str(out / 'desktop.png'), full_page=False)
    expect(page.locator('#results article')).to_have_count(12)
    page.locator('#next').click()
    expect(page.locator('#page')).to_contain_text('Page 2 of')
    page.get_by_role('button', name='Remove State: OR').click()
    expect(page.locator('#page')).to_contain_text('Page 1 of')
    expect(page.locator('#active-filters')).not_to_contain_text('State: OR')
    # A keyboard-accessible save dialog with Escape and focus return.
    page.locator('#open-save').focus()
    page.keyboard.press('Enter')
    expect(page.locator('#save-dialog')).to_be_visible()
    expect(page.locator('#search-name')).to_be_focused()
    page.keyboard.press('Escape')
    expect(page.locator('#save-dialog')).not_to_be_visible()
    expect(page.locator('#open-save')).to_be_focused()
    # Mobile: draft changes make no request until Apply; drawer traps focus.
    mobile = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    mobile.on('pageerror', lambda e: errors.append(str(e)))
    mobile.goto(base)
    expect(mobile.locator('#results article')).to_have_count(12)
    assert not mobile.evaluate('document.documentElement.scrollWidth > innerWidth')
    mobile.evaluate('window.designMarker = 321')
    calls = []
    mobile.on('request', lambda r: calls.append(r.url) if '/api/lots?' in r.url else None)
    mobile.locator('#open-filters').click()
    expect(mobile.locator('#close-filters')).to_be_focused()
    mobile.keyboard.press('Shift+Tab')
    expect(mobile.locator('#filters button[type=reset]')).to_be_focused()
    mobile.keyboard.press('Tab')
    expect(mobile.locator('#close-filters')).to_be_focused()
    mobile.locator('input[data-filter=state]').fill('OR')
    mobile.locator('input[data-filter=state]').press('Tab')
    mobile.wait_for_timeout(150)
    assert not calls, 'Mobile draft change fetched before Apply'
    mobile.locator('#filters button[type=submit]').click()
    expect(mobile.locator('#active-filters')).to_contain_text('State: OR')
    expect(mobile.locator('#open-filters')).to_have_attribute('aria-expanded', 'false')
    mobile.wait_for_function("[...document.querySelectorAll('.lot-photo img')].some(img => img.complete && img.naturalWidth > 0)", timeout=25000)
    mobile.set_viewport_size({'width': 390, 'height': 1100})
    mobile.screenshot(path=str(out / 'mobile.png'), full_page=False)
    mobile.set_viewport_size({'width': 390, 'height': 844})
    assert mobile.evaluate('window.designMarker') == 321
    expect(mobile.locator('#open-filters')).to_be_focused()
    mobile.locator('#open-filters').click()
    mobile.keyboard.press('Escape')
    expect(mobile.locator('#open-filters')).to_be_focused()
    mobile.locator('#open-save').click()
    mobile.locator('#search-name').fill('Responsive UI verification')
    mobile.locator('#save-button').click()
    expect(mobile.locator('#saved-status')).to_have_text('Saved Responsive UI verification')
    mobile.locator('#open-filters').click()
    mobile.locator('input[data-filter=state]').fill('WA')
    mobile.locator('#filters button[type=submit]').click()
    expect(mobile.locator('#active-filters')).to_contain_text('State: WA')
    saved_row = mobile.locator('#saved-searches article').filter(has=mobile.get_by_text('Responsive UI verification', exact=True))
    saved_row.get_by_role('button', name='Open', exact=True).click()
    expect(mobile.locator('#active-filters')).to_contain_text('State: OR')
    expect(mobile.locator('#page')).to_contain_text('Page 1 of')
    assert mobile.evaluate('window.designMarker') == 321
    saved_row.get_by_role('button', name='Delete', exact=True).click()
    expect(mobile.locator('#saved-status')).to_have_text('Deleted Responsive UI verification')
    # A test-only response exercises missing, broken and offscreen photos.
    test = browser.new_page(viewport={'width': 1440, 'height': 1040})
    test.on('pageerror', lambda e: errors.append(str(e)))
    payload = {'items': [{
        'lot_number': str(90000000 + i), 'year': 2020, 'make': 'TEST', 'model': 'Photo state',
        'state': 'OR', 'city': 'Test', 'currency': 'USD', 'price': 1000,
        'thumbnail_url': None if i == 0 else f'https://cs.copart.com/design-check/{i}.jpg'
    } for i in range(12)], 'total': 12, 'page': 1, 'pages': 1, 'page_size': 12}
    test.route('**/api/lots?**', lambda route: route.fulfill(json=payload))
    requested = []
    def broken(route):
        requested.append(route.request.url)
        route.fulfill(status=404, body='missing')
    test.route('https://cs.copart.com/design-check/**', broken)
    test.goto(base)
    expect(test.locator('#results article')).to_have_count(12)
    expect(test.locator('#results article').nth(0)).to_contain_text('Photo not available')
    expect(test.locator('#results article').nth(1).locator('img')).to_have_count(0)
    expect(test.locator('#results article').nth(1)).to_contain_text('Photo not available')
    assert not any('/11.jpg' in url for url in requested), 'Distant offscreen photo loaded eagerly'
    assert len(requested) == len(set(requested)), 'Broken image retried repeatedly'
    assert not errors, errors
    print(json.dumps({'desktop': 'passed', 'mobile': 'passed', 'keyboard': 'passed',
          'missing_broken_lazy_photos': 'passed', 'displayed_images_only': True,
          'live_image_requests_on_initial_page': initial_image_count, 'screenshots': ['desktop.png','mobile.png']}))
    browser.close()
