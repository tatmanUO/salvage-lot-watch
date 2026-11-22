"""Live Chromium: describe → draft → review → edit → search → save → reopen.
Only creates/deletes its own guest saved search; never modifies inventory.
"""
import os,json,time
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://web:8000')
with sync_playwright() as p:
 b=p.chromium.launch();page=b.new_page(viewport={'width':1440,'height':1050});errors=[];queries=[]
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.on('request',lambda r:queries.append(r.url) if '/api/lots?' in r.url else None)
 page.goto(base+'/');expect(page.locator('#results article').first).to_be_visible(timeout=30000)
 sentence='Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now'
 page.locator('#describe-search > summary').click()
 page.locator('#search-description').fill(sentence)
 before=len(queries);page.locator('#build-search').click();expect(page.locator('#search-draft')).to_be_visible(timeout=30000)
 expect(page.locator('#apply-draft')).to_be_enabled()
 assert len(queries)==before,'Build must not execute an inventory search'
 expect(page.locator('[data-filter=variant]')).to_have_value('SUBARU_WRX')
 expect(page.locator('[data-filter=year_min]')).to_have_value('2002');expect(page.locator('[data-filter=year_max]')).to_have_value('2003')
 expect(page.locator('[data-filter=buy_now]')).to_be_checked()
 expect(page.locator('[data-filter=city]')).to_have_value('EUGENE')
 page.locator('[data-filter=year_max]').select_option('2004');assert len(queries)==before
 with page.expect_response(lambda r:'/api/lots?' in r.url) as response:page.locator('#apply-draft').click()
 result=response.value.json()
 criteria={'variant':'SUBARU_WRX','make':'SUBARU','year_min':'2002','year_max':'2004','city':'EUGENE','state':'OR','vehicle_type':'V','buy_now':'true'}
 manual=page.evaluate('(c)=>Site.api("/api/lots?"+new URLSearchParams({...c,page_size:"12",sort:"lot"}))',criteria)
 assert result['total']==manual['total'] and [x['lot_number'] for x in result['items']]==[x['lot_number'] for x in manual['items']]
 name='Parser browser verification '+str(time.time_ns())
 page.locator('#open-save').click();page.locator('#search-name').fill(name)
 with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/api/saved-searches')) as saved:page.locator('#save-button').click()
 sid=saved.value.json()['id'];saved_criteria=saved.value.json()['criteria']
 assert 'text' not in saved.value.json() and saved_criteria['year_max']=='2004'
 page.locator('#filters button[type=reset]').click()
 expect(page.locator('#results article').first).to_be_visible(timeout=30000)
 page.locator('#saved-panel').evaluate('(el)=>el.open=true')
 entry=page.locator('#saved-searches').get_by_text(name,exact=True).locator('..')
 entry.get_by_role('button',name='Open',exact=True).click()
 expect(page.locator('[data-filter=variant]')).to_have_value('SUBARU_WRX');expect(page.locator('[data-filter=year_max]')).to_have_value('2004')
 expect(page.locator('#result-total')).to_have_text(str(result['total']))
 page.locator('#search-description').fill('Tesla under $8k');page.locator('#build-search').click()
 expect(page.locator('#draft-issues')).to_contain_text('Choose a price field')
 expect(page.locator('#apply-draft')).to_be_disabled()
 expect(page.locator('#draft-ack-row')).to_be_visible()
 page.locator('#cancel-draft').click()
 page.evaluate('(id)=>Site.api("/api/saved-searches/"+id,{method:"DELETE"})',sid)
 page.set_viewport_size({'width':390,'height':844});page.locator('#open-filters').click();page.locator('#search-description').fill(sentence);page.locator('#build-search').click()
 expect(page.locator('#apply-draft')).to_be_enabled();page.locator('#edit-draft-filters').click();expect(page.locator('#filter-panel')).to_be_visible()
 assert not errors,errors
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'mobile horizontal overflow'
 print(json.dumps({'draft_filters':criteria,'matches':result['total'],'edit_before_search':'passed','manual_parity':'passed','save_reopen':'passed','ambiguity_blocked':'passed','mobile_review':'passed'}))
 b.close()
