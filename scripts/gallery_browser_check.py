"""Live source gallery check: all frames, wraparound, grid/list and detail arrows."""
import os,json
from playwright.sync_api import sync_playwright,expect
base=os.getenv('INVENTORY_URL','http://127.0.0.1:8000')
with sync_playwright() as p:
 browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];requested=[]
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.on('request',lambda r:requested.append(r.url) if r.resource_type=='image' else None)
 page.goto(base+'/?state=OR&make=LEXUS&page_size=12&view=grid')
 expect(page.locator('#results article').first).to_be_visible()
 card=page.locator('#results article').first;lot=card.get_attribute('data-lot')
 data=page.evaluate('(id)=>Site.api(`/api/lots/${id}/photos`)',lot);photos=data['photos'];count=len(photos)
 assert count>=2, (lot,count)
 page.evaluate('window.galleryNavigationMarker=1')
 image=card.locator('.lot-photo img');forward=card.get_by_role('button',name=f'Next photo of lot {lot}',exact=True)
 expect(forward).to_be_enabled()
 visited=[]
 for index in range(1,count+1):
  forward.click();position=index%count
  expect(card.locator('.photo-counter')).to_have_text(f'{position+1} / {count}')
  page.wait_for_function('(x)=>{const img=document.querySelector(`[data-lot="'+lot+'"] .lot-photo img`);return img.complete && img.naturalWidth>0 && [x.standard,x.thumbnail].includes(img.src)}',arg=photos[position])
  visited.append(image.get_attribute('src'))
 assert len(set(visited))==count
 assert page.evaluate('window.galleryNavigationMarker')==1
 assert not any('_hrs.' in u or '_vhrs.' in u for u in requested)
 page.locator('#list-view').click()
 expect(page.locator('#results')).to_have_class('results-grid list-view')
 card=page.locator(f'#results article[data-lot="{lot}"]');expect(card.locator('img')).to_have_attribute('src',photos[0]['thumbnail'])
 card.get_by_role('button',name=f'Next photo of lot {lot}',exact=True).click();expect(card.locator('img')).to_have_attribute('src',photos[1]['thumbnail'])
 card.locator('.vehicle-title').click();expect(page.locator('#vehicle-name')).not_to_have_text('Loading vehicle…')
 expect(page.locator('#photo-position')).to_have_text(f'1 / {count}')
 for index in range(1,count+1):
  page.locator('#photo-next').click();position=index%count
  expect(page.locator('#photo-position')).to_have_text(f'{position+1} / {count}')
  expect(page.locator('#main-photo')).to_have_attribute('src',photos[position]['standard'])
 page.locator('#photo-previous').click();expect(page.locator('#photo-position')).to_have_text(f'{count} / {count}')
 assert not any('_hrs.' in u or '_vhrs.' in u for u in requested)
 page.locator('#fullscreen-photo').click();expect(page.locator('#high-photo')).to_have_attribute('src',photos[-1]['high'])
 page.locator('#viewer-close').click();expect(page.locator('#photo-viewer')).not_to_be_visible()
 page.locator('#back-search').click();expect(page.locator('#list-view')).to_have_attribute('aria-pressed','true')
 assert not errors,errors
 print(json.dumps({'lot':lot,'photo_count':count,'distinct_photos_visited':len(set(visited)),'search_grid_arrows':'passed','list_thumbnail_arrows':'passed','detail_arrows_wraparound':'passed','high_resolution_only_on_open':True,'return_to_list':'passed'}))
 browser.close()
