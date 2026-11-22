"""Browser lifecycle test in isolated fixture DB or live local inventory."""
import argparse
import os
from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument('phase', choices=['create', 'verify', 'delete'])
parser.add_argument('--name', default='Fixture persistence verification')
parser.add_argument('--expect-lot')
args = parser.parse_args()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    base = os.getenv('INVENTORY_URL', 'http://127.0.0.1:8000').rstrip('/')
    page.goto(base)
    expect(page.locator('#save-button')).to_be_enabled()
    page.locator('#page-size').select_option('2')
    expect(page.locator('#results article')).to_have_count(2)
    page.evaluate('window.savedMarker = 42')
    if args.phase == 'create':
        page.locator('input[data-filter=state]').fill('OR')
        page.locator('input[data-filter=state]').press('Tab')
        expect(page.locator('#save-button')).to_be_enabled()
        expect(page.locator('#results')).to_have_attribute('aria-busy', 'false')
        page.locator('#open-save').click()
        page.locator('#search-name').fill(args.name)
        page.locator('#save-button').click()
        expect(page.locator('#saved-status')).to_have_text('Saved ' + args.name)
        page.reload()
        page.locator('#page-size').select_option('2')
        page.locator('#show-saved').click()
        expect(page.locator('#saved-searches')).to_contain_text(args.name)
    page.locator('#show-saved').click()
    row = page.locator('#saved-searches article').filter(has=page.get_by_text(args.name, exact=True))
    expect(row).to_have_count(1)
    if args.phase == 'create': page.evaluate('window.savedMarker = 42')
    row.get_by_role('button', name='Open', exact=True).click()
    expect(page.locator('input[data-filter=state]')).to_have_value('OR')
    expect(page.locator('#page')).to_contain_text('Page 1 of')
    expect(page.locator('#saved-status')).to_have_text('Opened ' + args.name)
    assert page.evaluate('window.savedMarker') == 42
    actual = page.evaluate("async () => (await fetch('/api/lots?state=OR&page_size=100')).json()")
    expect(page.locator('#status')).to_have_text(f"{actual['total']} lots found")
    if actual['items']:
        expect(page.locator('#results')).to_contain_text(actual['items'][0]['lot_number'])
    if args.expect_lot:
        assert args.expect_lot in {item['lot_number'] for item in actual['items']}
    if args.phase == 'verify' and actual['total'] > 2:
        first = page.locator('#results').inner_text()
        page.locator('#next').click()
        expect(page.locator('#page')).to_contain_text('Page 2 of')
        expect(page.locator('#results')).not_to_have_text(first)
        row.get_by_role('button', name='Open', exact=True).click()
        expect(page.locator('#page')).to_contain_text('Page 1 of')
        assert page.evaluate('window.savedMarker') == 42
    if args.phase == 'delete':
        row.get_by_role('button', name='Delete', exact=True).click()
        expect(page.locator('#saved-status')).to_have_text('Deleted ' + args.name)
        page.reload()
        page.locator('#show-saved').click()
        expect(page.locator('#saved-searches')).not_to_contain_text(args.name)
    assert not errors, errors
    browser.close()
print(f'Saved-search browser {args.phase} passed: reload, current inventory and no-navigation reopen')
