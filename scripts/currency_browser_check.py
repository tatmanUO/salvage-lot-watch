"""Currency display and admin schedule checks against isolated seeded inventory."""
import os
from playwright.sync_api import sync_playwright,expect
BASE=os.getenv('INVENTORY_URL','http://slw-currency-preview:8000')
with sync_playwright() as p:
 b=p.chromium.launch();page=b.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
 page.route('https://cs.copart.com/**',lambda r:r.abort())
 page.goto(BASE+'/?lot_number=70000001');select=page.locator('#display-currency');expect(select.locator('option')).to_have_count(20)
 source=page.locator('.buy-now').inner_text();select.select_option('EUR');expect(page.locator('.buy-now')).to_contain_text('€');expect(page.locator('.buy-now')).not_to_contain_text('USD');expect(page.locator('.buy-now')).not_to_contain_text('≈')
 page.reload();expect(select).to_have_value('EUR');expect(page.locator('.buy-now')).to_contain_text('€')
 page.locator('.fee-toggle').first.click();expect(page.locator('#price-fee-breakdown')).to_contain_text('€');expect(page.locator('#price-fee-dialog form')).to_have_count(0)
 page.goto(BASE+'/lots/70000001');expect(page.locator('#vehicle-summary')).to_contain_text('€');count=page.locator('#vehicle-summary>div').count();select.select_option('CAD');expect(page.locator('#vehicle-summary')).to_contain_text('$');expect(page.locator('#vehicle-summary>div')).to_have_count(count)
 page.goto(BASE+'/saved-searches');page.evaluate("async()=>await Site.api('/api/auth/signin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'currency-admin@example.test',password:'Fixture-only-password-46!'})})")
 page.goto(BASE+'/admin');page.locator('#tab-settings').click();form=page.locator('#currency-admin-form');expect(form.locator('input')).to_have_value('60');expect(page.get_by_role('link',name='Frankfurter API')).to_have_attribute('href','https://frankfurter.dev/')
 form.locator('input').fill('120');form.locator('button').click();expect(page.locator('#currency-admin-status')).to_contain_text('Currency update interval saved.')
 select.select_option('EUR');page.reload();expect(select).to_have_value('EUR');page.locator('#tab-settings').click();expect(form.locator('input')).to_have_value('120')
 page.set_viewport_size({'width':390,'height':844});page.goto(BASE+'/?lot_number=70000001');expect(select).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
 assert not errors,errors
 print('PASS: 20 currencies, selected currency only, guest and account persistence, converted fee breakdown, detail redraw, admin interval/provider, mobile layout.')
 b.close()
