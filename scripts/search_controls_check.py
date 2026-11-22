"""Live Chromium regression for search controls; no inventory mutations."""
import os,json
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://web:8000')
with sync_playwright() as p:
 browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];images=[]
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.on('request',lambda r:images.append(r.url) if r.resource_type=='image' else None)
 page.goto(base+'/?state=OR&make=LEXUS&view=list');expect(page.locator('#results article').first).to_be_visible()
 data=page.evaluate("()=>Site.api('/api/filter-options')")
 values=data['options']['cylinders'];numeric=[int(x) for x in values if x.isdigit()];assert numeric==sorted(numeric),values
 assert not any('_hrs.' in url for url in images)
 first=page.locator('#results article').first;lot=first.get_attribute('data-lot');url=page.url
 first.get_by_role('button',name=f'Enlarge photos of lot {lot}').click()
 expect(page.locator('#photo-viewer')).to_be_visible();expect(page.locator('#search-high-photo')).to_be_visible(timeout=30000)
 initial=page.locator('#search-high-photo').get_attribute('src');page.locator('#search-viewer-next').click()
 expect(page.locator('#search-high-photo')).not_to_have_attribute('src',initial)
 page.keyboard.press('ArrowLeft');expect(page.locator('#search-high-photo')).to_have_attribute('src',initial)
 page.keyboard.press('Escape');expect(page.locator('#photo-viewer')).not_to_be_visible();assert page.url==url
 page.goto(base+'/?zip=97402&radius=1000&sort=nearest')
 expect(page.locator('#radius-locations')).to_be_visible(timeout=60000)
 assert page.locator('#radius-locations > .radius-city-list > .radius-city').count()<=6
 city=page.locator('#radius-locations > .radius-city-list button').first;label=city.get_attribute('aria-label')
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'exclude_city' in r.url):city.click()
 expect(page.locator('#radius-locations button[aria-label="'+label.replace('Exclude','Include',1)+'"]')).to_be_visible()
 page.locator('#clear-sort-zip').click();expect(page.locator('#sort')).to_have_value('year_desc');expect(page.locator('#results article').first).to_be_visible()
 page.locator('#sort').select_option('nearest');page.locator('#query-origin').fill('97402');page.locator('#query-origin').press('Enter')
 expect(page.locator('#results article').first).to_be_visible()
 page.locator('#filters button[type=reset]').click();expect(page.locator('#sort')).to_have_value('year_desc');expect(page.locator('#results article').first).to_be_visible()
 page.wait_for_function("document.querySelector('#results').getAttribute('aria-busy')==='false'")
 dates=page.locator('[data-filter=has_sale_date]').locator('xpath=ancestor::details')
 if not dates.evaluate('(el)=>el.open'):dates.locator('summary').click()
 expect(page.locator('[data-filter=has_sale_date]')).to_be_visible()
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'has_sale_date=true' in r.url) as result:page.locator('[data-filter=has_sale_date]').check()
 payload=result.value.json();assert payload['items'] and all(x.get('sale_date') for x in payload['items'])
 assert not errors,errors
 print(json.dumps({'cylinders':values,'photo_modal':'passed','radius_cities_exclusion':'passed','clear_zip_default_sort':'passed','reset_from_nearest':'passed','dated_lots':'passed'}))
 browser.close()
