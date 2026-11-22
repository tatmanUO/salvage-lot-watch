"""Read-only mocked card prices against the isolated price preview."""
import json
from playwright.sync_api import sync_playwright,expect
BASE='http://slw-prices-preview:8000'
base=dict(year=2020,make='TOYOTA',model='SUPRA',city='EUGENE',state='OR',currency='USD',current_bid=500)
items=[dict(base,lot_number='1',price=3000,bin_initial_price=4000),dict(base,lot_number='2',price=3500),dict(base,lot_number='3',price=None),dict(base,lot_number='4',price=4000,bin_initial_price=4000)]
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
    page.route('**/api/lots?*',lambda r:r.fulfill(content_type='application/json',body=json.dumps(dict(items=items,total=4,page=1,pages=1,page_size=12,warnings=[],locations=[]))))
    page.goto(BASE);expect(page.locator('.lot-card:not(.skeleton)')).to_have_count(4)
    def verify():
        expect(page.locator('.price-before')).to_have_count(1);expect(page.locator('.price-before')).to_have_text('$4,000');expect(page.locator('.price-current')).to_contain_text('$3,000')
        before=page.locator('.price-before').bounding_box();after=page.locator('.price-current').bounding_box();assert after['y']>=before['y']+before['height']-1
        assert 'line-through' in page.locator('.price-before').evaluate('e=>getComputedStyle(e).textDecorationLine')
    verify();page.locator('#list-view').click();verify();page.set_viewport_size({'width':390,'height':844});verify();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.locator('#grid-view').click();verify();assert not errors,errors
    print('Grid/list and mobile: initial $4,000 struck through above latest $3,000; no strike-through for unchanged, missing, or equal prices; no page errors or overflow.')
    browser.close()
