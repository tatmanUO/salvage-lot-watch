"""Live desktop/mobile review: detailed sections, wrapped photos and field help."""
import os,json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://web:8000');out=Path(os.getenv('SCREENSHOT_DIR','/tmp/slw-review'));out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch();page=b.new_page(viewport={'width':1440,'height':1050});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.goto(base+'/lots/41630636');expect(page.locator('#main-photo')).to_be_visible(timeout=30000)
 page.wait_for_function("()=>{const img=document.querySelector('#main-photo');return img.complete&&img.naturalWidth>0}",timeout=30000)
 thumbs=page.locator('#photo-thumbnails button');expect(thumbs.nth(11)).to_be_visible(timeout=30000)
 rows=page.locator('#photo-thumbnails').evaluate('(el)=>new Set([...el.children].map(x=>Math.round(x.getBoundingClientRect().top))).size');assert rows>=2,rows
 assert page.locator('#photo-thumbnails').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
 expect(page.locator('#explore-copart')).to_have_attribute('href','https://www.copart.com/lot/41630636')
 assert page.locator('#vehicle-sections a').count()>=6
 assert not page.locator('#info-source-metadata').evaluate('(el)=>el.open')
 page.locator('#vehicle-sections a').filter(has_text='Source metadata').click();assert page.locator('#info-source-metadata').evaluate('(el)=>el.open')
 page.locator('#info-source-metadata summary').click();page.evaluate('scrollTo(0,0)');page.screenshot(path=str(out/'detail-desktop.png'),full_page=True)
 page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(out/'detail-mobile.png'),full_page=True)
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 mobile_rows=page.locator('#photo-thumbnails').evaluate('(el)=>new Set([...el.children].map(x=>Math.round(x.getBoundingClientRect().top))).size');assert mobile_rows>=3,mobile_rows
 page.set_viewport_size({'width':1440,'height':1050});page.goto(base+'/?state=OR&make=LEXUS')
 expect(page.locator('#results article').first).to_be_visible(timeout=30000)
 page.locator('[data-filter=make]').hover();page.wait_for_timeout(400);expect(page.locator('#field-help-tooltip')).to_be_hidden();expect(page.locator('#field-help-tooltip')).to_be_visible(timeout=1800)
 expect(page.locator('#field-help-tooltip')).to_contain_text('manufacturers')
 page.keyboard.press('Escape');expect(page.locator('#field-help-tooltip')).to_be_hidden()
 page.mouse.move(0,0);page.locator('#query-origin').focus();expect(page.locator('#field-help-tooltip')).to_be_hidden();page.keyboard.press('Escape')
 # Readable labels still submit their exact source values.
 assert page.evaluate("displayChoice('engine','0.150000L 1')")=='0.15L 1'
 assert page.evaluate("displayChoice('run_status','DEFAULT')")=='NONE'
 assert 'Engine starts' in page.evaluate("displayChoice('condition_type','S')")
 with page.expect_response(lambda r:'/api/lots?' in r.url and 'reverse=true' in r.url) as response:page.locator('#reverse-sort').click()
 assert response.value.status==200
 expect(page.locator('#reverse-sort')).to_have_attribute('aria-pressed','true')
 page.reload();expect(page.locator('#reverse-sort')).to_have_attribute('aria-pressed','true')
 expect(page.locator('#results article').first).to_be_visible();page.wait_for_function("()=>{const img=document.querySelector('#results article img');return img?.complete&&img.naturalWidth>0}",timeout=30000);page.screenshot(path=str(out/'search-desktop.png'),full_page=True)
 page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(out/'search-mobile.png'),full_page=True)
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 assert not errors,errors
 print(json.dumps({'thumbnail_rows_desktop':rows,'thumbnail_rows_mobile':mobile_rows,'organized_sections':'passed','source_button':'passed','one_second_tooltips':'passed','reverse_restores':'passed','readable_values':'passed','screenshots':str(out)}))
 b.close()
