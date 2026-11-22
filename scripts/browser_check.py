"""Run against a fresh stack after importing the synthetic fixture."""
import os
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(os.getenv('INVENTORY_URL', 'http://127.0.0.1:8000'))
    page.wait_for_function("document.querySelector('#status').textContent === '6 lots found'")
    page.locator('#page-size').select_option('2')
    expect(page.locator('#results article')).to_have_count(2)
    page.evaluate('window.noReloadMarker = 42')
    page.locator('input[data-filter=state]').fill('OR')
    page.locator('input[data-filter=state]').press('Tab')
    page.wait_for_function("document.querySelector('#status').textContent === '3 lots found'")
    assert page.evaluate('window.noReloadMarker') == 42
    expect(page.locator('#results')).to_contain_text('Lot 00010001')
    expect(page.locator('#results')).to_contain_text('Lot 00010002')
    page.locator('#next').click()
    page.wait_for_function("document.querySelector('#page').textContent === 'Page 2 of 2'")
    expect(page.locator('#results article')).to_have_count(1)
    expect(page.locator('#results')).to_contain_text('Lot 00010005')
    page.locator('input[data-filter=state]').fill('ZZ')
    page.locator('input[data-filter=state]').press('Tab')
    page.wait_for_function("document.querySelector('#status').textContent.includes('No lots match')")
    expect(page.locator('#results article')).to_have_count(0)
    # Hold a real request until the visible loading state has been checked.
    held = []
    page.route('**/api/lots?**', lambda route: held.append(route))
    page.locator('button[type=submit]').click()
    expect(page.locator('#status')).to_have_text('Loading inventory…')
    expect(page.locator('#results')).to_have_attribute('aria-busy', 'true')
    page.wait_for_timeout(100)
    assert held
    held.pop().continue_()
    page.wait_for_function("document.querySelector('#status').textContent.includes('No lots match')")
    page.unroute('**/api/lots?**')
    page.route('**/api/lots?**', lambda route: route.fulfill(status=503, content_type='application/json', body='{"error":"Test unavailable"}'))
    page.locator('button[type=submit]').click()
    page.wait_for_function("document.querySelector('#status').textContent.includes('Test unavailable')")
    page.unroute('**/api/lots?**')
    page.locator('button[type=reset]').click()
    page.wait_for_function("document.querySelector('#status').textContent === '6 lots found'")
    expect(page.locator('#results article')).to_have_count(2)
    assert page.evaluate('window.noReloadMarker') == 42
    browser.close()
print('Browser results, filter, pagination, no-reload, loading, empty, error and real API recovery checks passed')
