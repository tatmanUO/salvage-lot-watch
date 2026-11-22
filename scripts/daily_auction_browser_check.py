"""Browser integration against an explicitly isolated slw-daily-preview container."""
import base64
from playwright.sync_api import sync_playwright,expect
BASE='http://slw-daily-preview:8000'
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("sessionStorage.setItem('slw.distanceZip','97401');sessionStorage.setItem('slw.ipAttempted','yes')")
    pixel=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
    page.route('https://cs.copart.com/**',lambda r:r.fulfill(content_type='image/png',body=pixel))
    page.goto(BASE+'/watchlist');page.wait_for_function('window.Site && Site.user()===null')
    watch=page.evaluate("async()=>await Site.api('/api/watchlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lot_id:'70000001'})})")
    page.reload();page.get_by_label('Daily auction list',exact=True).check()
    page.wait_for_function("()=>document.querySelector('.watch-feedback')?.textContent==='Saved'")
    # Close any guest notice before navigating.
    page.goto(BASE+'/saved-searches');page.wait_for_function('!!window.Site')
    saved=page.evaluate("async()=>await Site.api('/api/saved-searches',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'Daily fixture cars',criteria:{}})})")
    page.reload();page.get_by_label('Daily auction list',exact=True).check()
    page.wait_for_function("async()=>{const x=await Site.api('/api/saved-searches');return x.items[0].daily_auction}")
    page.goto(BASE+'/daily-auctions');expect(page.locator('#daily-status')).to_contain_text('vehicles this week')
    expect(page.locator('.daily-day-link')).to_have_count(6);expect(page.locator('#daily-manage-notifications')).not_to_be_visible()
    expect(page.locator('.daily-delivery')).not_to_have_attribute('open','')
    data=page.evaluate("async()=>await Site.api('/api/daily-auctions?zip=97401')")
    assert len(data['items'])==6,data
    first=next(x for x in data['items'] if x['lot_id']=='70000001');assert first['sources']==['Watchlist','Daily fixture cars']
    expect(page.locator('.daily-auction-card')).to_have_count(6)
    page.locator('#daily-create-account').click();page.locator('#auth-email').fill('daily-browser@example.com');page.locator('#auth-password').fill('Fixture-only-password-46!');page.locator('#auth-submit').click()
    expect(page.locator('#daily-status')).to_contain_text('1 watched vehicles and 1 saved searches')
    page.goto(BASE+'/auction-notifications');form=page.locator('#auction-notifications-form');expect(form.locator('[name=timezone]')).to_have_value('America/Los_Angeles')
    form.locator('[name=enabled]').check();form.locator('[name=time]').fill('08:30');form.locator('button').click();expect(page.locator('#auction-notification-status')).to_have_text('Auction notification settings saved.')
    page.reload();expect(form.locator('[name=time]')).to_have_value('08:30');expect(form.locator('[name=enabled]')).to_be_checked()
    form.locator('[name=timezone_auto]').uncheck();form.locator('[name=timezone]').select_option('America/New_York');form.locator('button').click();expect(page.locator('#auction-notification-status')).to_have_text('Auction notification settings saved.')
    page.reload();expect(form.locator('[name=timezone]')).to_have_value('America/New_York');expect(form.locator('[name=timezone_auto]')).not_to_be_checked();page.goto(BASE+'/daily-auctions');expect(page.locator('.daily-day-link')).to_have_count(6)
    title=page.locator('#daily-week-title').inner_text();page.locator('#daily-next').click();page.wait_for_function('(before)=>document.querySelector("#daily-week-title").textContent!==before',arg=title)
    page.locator('#daily-previous').click();expect(page.locator('#daily-week-title')).to_have_text(title)
    page.locator('.daily-auction-card h3 a').first.click();expect(page.locator('#back-search')).to_have_text('← Daily auction list');page.locator('#back-search').click();expect(page).to_have_url(BASE+'/daily-auctions')
    page.set_viewport_size({'width':390,'height':844});expect(page.locator('.daily-day-link')).to_have_count(6)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), 'Mobile page overflows'
    page.screenshot(path='/tmp/daily-auctions-mobile.png',full_page=True)
    assert not errors,errors
    print('Daily auction UI: source checkboxes, deduplication, 7-day calendar, ZIP time zone, account migration, settings persistence, week navigation, detail return, and mobile layout passed.')
    browser.close()
