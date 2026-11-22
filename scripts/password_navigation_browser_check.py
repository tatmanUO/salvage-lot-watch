"""Password forms, current-page navigation, and bulk daily list selection on isolated fixtures."""
import base64
from playwright.sync_api import sync_playwright,expect
BASE='http://slw-daily-preview:8000'
PASSWORD='Fixture-only-password-46!'
with sync_playwright() as p:
    browser=p.chromium.launch();context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    context.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes');sessionStorage.setItem('slw.distanceZip','97401')")
    pixel=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
    context.route('https://cs.copart.com/**',lambda r:r.fulfill(content_type='image/png',body=pixel))
    page.goto(BASE+'/');page.evaluate("async password=>await Site.api('/api/auth/signin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'daily-admin@example.test',password})})",PASSWORD)
    for path,label in [('/','Inventory'),('/saved-searches','Saved searches'),('/watchlist','Watchlist'),('/daily-auctions','Daily auction list'),('/alerts','Alerts'),('/settings','Account'),('/admin','Admin')]:
        page.goto(BASE+path);current=page.locator('.site-header nav[aria-label="Main"] [aria-current="page"]');expect(current).to_have_count(1);expect(current).to_contain_text(label);expect(current).to_be_visible()
        assert current.evaluate('e=>getComputedStyle(e).borderBottomColor')=='rgb(8, 104, 238)',(path,current.evaluate('e=>({color:getComputedStyle(e).borderBottomColor,width:getComputedStyle(e).borderBottomWidth})'))
        assert current.evaluate('e=>getComputedStyle(e,"::after").content') in ('none','normal')
    page.goto(BASE+'/');page.set_viewport_size({'width':390,'height':844});expect(page.locator('.site-header [aria-current="page"]')).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.set_viewport_size({'width':1440,'height':1000})
    target=page.evaluate("async password=>await Site.api('/api/admin/users',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'password-ui@example.test',password,role:'user',active:true})})",PASSWORD)
    page.goto(BASE+'/admin');page.locator('#tab-users').click();page.locator('#user-search').fill('password-ui@');page.get_by_role('button',name='Change password for password-ui@example.test',exact=True).click()
    page.locator('#reset-password-new').fill('Admin-reset-passphrase-73!');page.locator('#reset-password-confirm').fill('Mismatch-passphrase-73!');page.locator('#reset-password-form button').click();expect(page.locator('#reset-password-status')).to_have_text('New passwords do not match.')
    page.locator('#reset-password-confirm').fill('Admin-reset-passphrase-73!');page.locator('#reset-password-form button').click();expect(page.locator('#reset-password-dialog')).not_to_be_visible();expect(page.locator('#admin-message')).to_contain_text('Password changed for password-ui@example.test')
    user_context=browser.new_context(viewport={'width':1440,'height':1000});user_context.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')");user=user_context.new_page();user.on('pageerror',lambda e:errors.append(str(e)));user_context.route('https://cs.copart.com/**',lambda r:r.fulfill(content_type='image/png',body=pixel));user.goto(BASE+'/')
    user.evaluate("async()=>await Site.api('/api/auth/signin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'password-ui@example.test',password:'Admin-reset-passphrase-73!'})})")
    user.goto(BASE+'/settings');user.locator('#current-password').fill('Admin-reset-passphrase-73!');user.locator('#new-password').fill('User-new-passphrase-74!');user.locator('#confirm-password').fill('User-new-passphrase-74!');user.locator('#change-password-form button').click();expect(user.locator('#password-status')).to_contain_text('Password changed.')
    expect(user.locator('#new-password')).to_have_value('');user.reload();expect(user.locator('#account-trigger')).to_have_text('Account ▾')
    for lot in ('70000001','70000002'):user.evaluate("async lot=>await Site.api('/api/watchlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lot_id:lot})})",lot)
    user.goto(BASE+'/watchlist');expect(user.locator('.watch-card')).to_have_count(2);expect(user.locator('#daily-add-selected')).to_be_disabled();user.locator('#watchlist-select-all').check();user.locator('#daily-add-selected').click();expect(user.locator('#watchlist-status')).to_have_text('2 watched vehicles added to daily auction list.')
    for checkbox in user.get_by_label('Daily auction list',exact=True).all():expect(checkbox).to_be_checked()
    assert len(user.evaluate("async()=> (await Site.api('/api/daily-auctions')).items"))==2
    user.locator('#remove-watch-alerts').click();expect(user.locator('#watchlist-status')).to_have_text('Alerts turned off for 2 watched vehicles.');expect(user.locator('.watch-card')).to_have_count(2)
    for checkbox in user.locator('.watch-options input').all():expect(checkbox).not_to_be_checked()
    user.locator('#watchlist-select-all').uncheck();expect(user.locator('#daily-add-selected')).to_be_disabled();expect(user.locator('#remove-watch-alerts')).to_be_disabled()
    user.set_viewport_size({'width':390,'height':844});assert user.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.goto(BASE+'/');page.screenshot(path='/tmp/navigation-current.png',full_page=False)
    assert not errors,errors
    print('Password forms, mismatch validation, admin reset, own password change, current-session preservation, active-page underlines (all 7 pages/mobile), bulk daily selection, and bulk alert removal passed.')
    browser.close()
