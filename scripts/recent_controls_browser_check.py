"""Live UI checks for age windows, hover-only help, compact arrows and inline reset."""
import os,json
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://web:8000')
with sync_playwright() as p:
 b=p.chromium.launch();page=b.new_page(viewport={'width':1440,'height':1050});errors=[]
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')");page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(base+'/');expect(page.locator('#results article').first).to_be_visible(timeout=30000)
 expect(page.locator('#newly-added-options')).to_be_hidden();expect(page.locator('#bin-added-options')).to_be_hidden()
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'added_period=days' in r.url and 'added_count=1' in r.url):page.locator('[data-filter=newly_added]').check()
 expect(page.locator('#newly-added-options')).to_be_visible();expect(page.locator('[data-filter=added_count]')).to_have_value('1')
 page.locator('[data-filter=added_count]').fill('3')
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'added_period=months' in r.url and 'added_count=3' in r.url):page.locator('[data-filter=added_period]').select_option('months')
 page.locator('[data-filter=newly_added]').uncheck();expect(page.locator('#newly-added-options')).to_be_hidden()
 expect(page.locator('#buy-now-options')).to_be_hidden();page.locator('[data-filter=buy_now]').check();expect(page.locator('#buy-now-options')).to_be_visible()
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'bin_added_count=1' in r.url and 'bin_added_period=days' in r.url):page.locator('[data-filter=buy_now_recent]').check()
 expect(page.locator('#bin-added-options')).to_be_visible()
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'buy_now_recent' not in r.url and 'added_count' not in r.url):page.locator('#reset-filters-inline').click()
 expect(page.locator('#results article').first).to_be_visible(timeout=30000);expect(page.locator('#sort')).to_have_value('lot')
 expect(page.locator('[data-filter=buy_now_recent]')).not_to_be_checked();expect(page.locator('[data-filter=newly_added]')).not_to_be_checked()
 # Clicking or focusing never opens help immediately; mouse hover must last 1 sec.
 page.mouse.move(0,0);field=page.locator('[data-filter=make]');field.click();page.wait_for_timeout(350)
 expect(page.locator('#field-help-tooltip')).to_be_hidden();expect(page.locator('#choices-make')).to_be_visible()
 expect(page.locator('#field-help-tooltip')).to_be_visible(timeout=1800)
 tip=page.locator('#field-help-tooltip').bounding_box();menu=page.locator('#choices-make').bounding_box()
 assert not(tip['x']<menu['x']+menu['width'] and tip['x']+tip['width']>menu['x'] and tip['y']<menu['y']+menu['height'] and tip['y']+tip['height']>menu['y']), (tip,menu)
 page.mouse.move(0,0);expect(page.locator('#field-help-tooltip')).to_be_hidden();page.locator('#query-origin').focus();page.wait_for_timeout(1100);expect(page.locator('#field-help-tooltip')).to_be_hidden()
 page.locator('#list-view').click();arrow=page.locator('.list-view .photo-arrow').first
 size=arrow.bounding_box();assert size['width']==24 and size['height']==28,size
 assert '.58' in arrow.evaluate('(el)=>getComputedStyle(el).backgroundColor') or '0.58' in arrow.evaluate('(el)=>getComputedStyle(el).backgroundColor')
 assert not errors,errors
 print(json.dumps({'newly_added_hidden_until_selected':'passed','default_one_day':'passed','custom_three_months':'passed','bin_age_controls':'passed','inline_reset':'passed','hover_only_one_second':'passed','tooltip_avoids_options':'passed','smaller_transparent_list_arrows':'passed'}));b.close()
