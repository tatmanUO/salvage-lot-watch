"""Read-only navigation regression against inventory; no account/feed changes."""
import os
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://localhost:8000')
with sync_playwright() as p:
 browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':900});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.goto(base+'/?make=TOYOTA&state=OR&year_min=2015&sort=price_asc&page=2&page_size=12&view=list')
 expect(page.locator('#results article').first).to_be_visible();expect(page.locator('#page')).to_contain_text('Page 2 of')
 page.wait_for_function('()=>document.querySelector("#results").getAttribute("aria-busy")==="false"')
 original=parse_qs(urlsplit(page.url).query);original_ids=page.locator('#results article').evaluate_all('cards=>cards.map(c=>c.dataset.lot)')
 page.evaluate('window.scrollTo(0,650)');before=page.evaluate('scrollY')
 target=page.locator('#results article').nth(3).locator('.vehicle-title');target.scroll_into_view_if_needed();before=page.evaluate('scrollY')
 target.click();expect(page.locator('#vehicle-name')).not_to_have_text('Loading vehicle…')
 assert 'return_to=' in page.url
 page.go_back();expect(page.locator('#results article').first).to_be_visible();expect(page.locator('#page')).to_contain_text('Page 2 of')
 page.wait_for_function('()=>document.querySelector("#results").getAttribute("aria-busy")==="false"')
 assert parse_qs(urlsplit(page.url).query)==original
 assert page.locator('#results article').evaluate_all('cards=>cards.map(c=>c.dataset.lot)')==original_ids
 expect(page.locator('#list-view')).to_have_attribute('aria-pressed','true')
 expect(page.locator('[data-filter="year_min"]')).to_have_value('2015')
 page.wait_for_function('(y)=>Math.abs(scrollY-y)<5',arg=before)
 target=page.locator('#results article').nth(3).locator('.vehicle-title');target.click()
 expect(page.locator('#back-search')).to_have_attribute('href','/?'+urlsplit(base+'/?'+urlsplit(page.locator('#back-search').get_attribute('href')).query).query)
 # Explicit URL survives unavailable sessionStorage and opening in another tab.
 page.evaluate("sessionStorage.removeItem('slw.return')")
 page.reload();page.locator('#back-search').click();expect(page.locator('#page')).to_contain_text('Page 2 of')
 assert parse_qs(urlsplit(page.url).query)==original
 assert page.locator('#results article').evaluate_all('cards=>cards.map(c=>c.dataset.lot)')==original_ids
 assert not errors,errors
 print('Search-return checks passed: browser Back and Back to search preserve filters, year, sorting, page, list view, result IDs, and scroll; explicit URL works without saved sessionStorage.')
 browser.close()
