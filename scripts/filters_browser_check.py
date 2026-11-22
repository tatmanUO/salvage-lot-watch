"""Extended controls, saved criteria and mobile Apply using filter-sample.csv."""
import os
from playwright.sync_api import sync_playwright, expect

base = os.getenv('INVENTORY_URL', 'http://127.0.0.1:8000')
criteria = {'make': 'TOYOTA', 'model': 'CAMRY', 'state': 'OR', 'city': 'PORTLAND', 'zip': '97218',
    'title_type': 'SC', 'condition_type': 'D', 'vehicle_type': 'V', 'engine': '2.5L 4',
    'transmission': 'AUTOMATIC', 'fuel': 'GAS', 'drive': 'FRONT WHEEL DRIVE', 'cylinders': '4',
    'auction': 'OR - PORTLAND NORTH', 'body_style': 'SEDAN', 'sale_date_from': '2026-11-12',
    'sale_date_to': '2026-11-12', 'odometer_max': '60000', 'exclude_damage': 'BURN,FLOOD'}
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width':1440,'height':1000})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(base)
    expect(page.locator('#results article')).to_have_count(4)
    expect(page.locator('#options-make option[value="TOYOTA"]')).to_have_count(1)
    page.locator('input[data-filter=make]').fill('TOYOTA')
    page.locator('input[data-filter=make]').press('Tab')
    expect(page.locator('#options-model option[value="CAMRY"]')).to_have_count(1)
    expect(page.locator('#options-model option[value="CIVIC"]')).to_have_count(0)
    page.locator('#filters details').evaluate_all('(els)=>els.forEach(el=>el.open=true)')
    for key,value in criteria.items(): page.locator(f'[data-filter={key}]').fill(value)
    page.locator('[data-filter=wholesale]').check()
    page.locator('#filters button[type=submit]').click()
    expect(page.locator('#status')).to_have_text('1 lots found')
    expect(page.locator('#results')).to_contain_text('70000001')
    page.locator('#open-save').click()
    page.locator('#search-name').fill('Extended UI verification')
    page.locator('#save-button').click()
    expect(page.locator('#saved-status')).to_have_text('Saved Extended UI verification')
    page.reload()
    expect(page.locator('#results article')).to_have_count(4)
    page.locator('#show-saved').click()
    row=page.locator('#saved-searches article').filter(has=page.get_by_text('Extended UI verification',exact=True))
    row.get_by_role('button',name='Open',exact=True).click()
    expect(page.locator('#status')).to_have_text('1 lots found')
    for key,value in criteria.items(): expect(page.locator(f'[data-filter={key}]')).to_have_value(value)
    expect(page.locator('[data-filter=wholesale]')).to_be_checked()
    page.get_by_role('button',name='Remove Engine: 2.5L 4',exact=True).click()
    expect(page.locator('#active-filters')).not_to_contain_text('Engine: 2.5L 4')
    row.get_by_role('button',name='Delete',exact=True).click()
    expect(page.locator('#saved-status')).to_have_text('Deleted Extended UI verification')
    mobile=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
    mobile.on('pageerror',lambda e:errors.append(str(e)))
    mobile.goto(base)
    expect(mobile.locator('#results article')).to_have_count(4)
    calls=[]
    mobile.on('request',lambda r:calls.append(r.url) if '/api/lots?' in r.url else None)
    mobile.locator('#open-filters').click()
    mobile.locator('#filters details').evaluate_all('(els)=>els.forEach(el=>el.open=true)')
    mobile.locator('[data-filter=wholesale]').check()
    mobile.locator('[data-filter=zip]').fill('97218')
    mobile.locator('[data-filter=sale_date_from]').fill('2026-11-12')
    mobile.locator('[data-filter=sale_date_to]').fill('2026-11-12')
    mobile.locator('[data-filter=exclude_damage]').fill('BURN,FLOOD')
    mobile.locator('[data-filter=exclude_damage]').press('Tab')
    assert not calls
    mobile.locator('#filters button[type=submit]').click()
    expect(mobile.locator('#status')).to_have_text('1 lots found')
    expect(mobile.locator('#active-filters')).to_contain_text('Wholesale only')
    assert not mobile.evaluate('document.documentElement.scrollWidth>innerWidth')
    assert not errors, errors
    browser.close()
print('Extended desktop/mobile filters, make/model suggestions, saved restoration, chips, exclusions and Apply passed')
