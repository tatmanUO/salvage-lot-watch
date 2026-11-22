"""Browser IP-location integration, with a deterministic provider stub."""
import os,json
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://web:8000')
with sync_playwright() as p:
 b=p.chromium.launch();page=b.new_page(viewport={'width':1440,'height':1050});calls=[];errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 def provider(route):
  calls.append(route.request.url);route.fulfill(status=200,content_type='application/json',body=json.dumps({'country_code':'US','postal':'97402'}),headers={'Access-Control-Allow-Origin':'*'})
 page.route('https://ipapi.co/json/',provider)
 page.goto(base+'/')
 expect(page.locator('#query-origin')).to_be_visible();expect(page.locator('#query-origin')).to_have_value('97402',timeout=15000)
 expect(page.locator('#results article').first).to_be_visible(timeout=60000)
 page.wait_for_function("document.querySelector('#results').getAttribute('aria-busy')==='false'")
 assert page.locator('#results article .distance').count()==page.locator('#results article').count()
 assert 'distance_zip=97402' in page.url and 'radius=' not in page.url
 page.reload();expect(page.locator('#query-origin')).to_have_value('97402');expect(page.locator('#results article').first).to_be_visible(timeout=60000);assert len(calls)==1,calls
 page.locator('#sort').select_option('nearest');expect(page.locator('#query-distance')).to_have_value('100')
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'radius=133' in r.url) as response:
  page.locator('#query-distance').fill('133');page.locator('#query-distance').press('Enter')
 assert response.value.status==200,response.value.json()
 expect(page).to_have_url(__import__('re').compile(r'radius=133(?:&|$)'))
 page.wait_for_function("document.querySelector('#results').getAttribute('aria-busy')==='false'")
 page.reload();expect(page.locator('#query-distance')).to_have_value('133')
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'zip=' not in r.url):page.locator('#clear-sort-zip').click()
 expect(page.locator('#sort')).to_have_value('year_desc');expect(page.locator('#query-origin')).to_have_value('');expect(page.locator('#query-origin')).to_be_visible()
 page.reload();expect(page.locator('#query-origin')).to_have_value('');assert len(calls)==1
 # Provider failures leave normal results available and the ZIP editable.
 other=b.new_page();other.route('https://ipapi.co/json/',lambda r:r.fulfill(status=429,content_type='application/json',body='{"error":true}'))
 other.goto(base+'/');expect(other.locator('#ip-location-note')).to_contain_text('unavailable');expect(other.locator('#results article').first).to_be_visible(timeout=30000)
 assert not errors,errors
 print(json.dumps({'provider':'stubbed','zip_permanently_visible':'passed','auto_distance_without_filtering':'passed','session_cache':'passed','custom_radius_133':'passed','clear_and_reload':'passed','provider_failure':'passed'}));b.close()
