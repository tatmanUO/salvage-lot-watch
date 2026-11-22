"""Browser regression: shared photo zoom with mocked inventory/photos; no writes."""
import base64
import json
import os
from playwright.sync_api import sync_playwright, expect

base=os.getenv('INVENTORY_URL','http://localhost:8000')
photo='https://cs.copart.com/fixture/zoom.png'
lot={'lot_number':'00010001','year':2020,'make':'TOYOTA','model':'SUPRA','city':'EUGENE','state':'OR','thumbnail_url':photo,'gallery_url':'https://inventoryv2.copart.io/v1/lotImages/00010001','price':3000,'currency':'USD'}
photos=[{'thumbnail':photo+'?thumb='+str(i),'standard':photo+'?standard='+str(i),'high':photo+'?high='+str(i)} for i in range(2)]

def check_zoom(page,selector):
    image=page.locator(selector)
    page.wait_for_function('(selector)=>{const i=document.querySelector(selector);return i.complete && i.naturalWidth>0 && !i.hidden}',arg=selector)
    frame=image.locator('..').bounding_box()
    x,y=frame['x']+frame['width']*.35,frame['y']+frame['height']*.4
    for scale in (2,3,4):
        before=image.evaluate('e=>{const r=e.getBoundingClientRect(),m=getComputedStyle(e).transform;return {x:r.left,y:r.top,scale:m==="none"?1:new DOMMatrix(m).a}}')
        page.mouse.click(x,y)
        after=image.evaluate('e=>{const r=e.getBoundingClientRect();return {x:r.left,y:r.top,scale:new DOMMatrix(getComputedStyle(e).transform).a}}')
        assert after['scale']==scale,after
        assert abs(after['x']+(x-before['x'])/before['scale']*scale-x)<1
        assert abs(after['y']+(y-before['y'])/before['scale']*scale-y)<1
    page.mouse.click(x,y)
    assert image.evaluate('e=>getComputedStyle(e).transform')=='none'

with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
    page.route('**/api/lots?*',lambda r:r.fulfill(content_type='application/json',body=json.dumps(dict(items=[lot],total=1,page=1,pages=1,warnings=[],locations=[]))))
    page.route('**/api/lots/00010001/photos',lambda r:r.fulfill(content_type='application/json',body=json.dumps(dict(photos=photos))))
    page.route('https://cs.copart.com/**',lambda r:r.fulfill(content_type='image/png',body=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')))
    page.goto(base);page.locator('.enlarge-photo').click();check_zoom(page,'#search-high-photo')
    page.locator('#search-high-photo').click();page.locator('#search-viewer-next').click()
    assert page.locator('#search-high-photo').evaluate('e=>e.style.transform')==''
    page.locator('#search-viewer-close').click();page.locator('.enlarge-photo').click()
    assert page.locator('#search-high-photo').evaluate('e=>e.style.transform')==''
    # The shared module also preserves the existing detail-page behavior.
    page.goto(base+'/lots/00010001');check_zoom(page,'#main-photo')
    page.locator('#fullscreen-photo').click();check_zoom(page,'#high-photo')
    assert not errors,errors
    print('Click-centered 200/300/400/original zoom passed in search Enlarge, detail, and fullscreen; photo navigation and reopen reset zoom.')
    browser.close()
