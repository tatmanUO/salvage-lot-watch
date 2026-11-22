"""Contextual choices, lasting searches and card updates on isolated fixtures."""
import base64
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://slw-search-preview:8000'
PIXEL=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
with sync_playwright() as p:
    browser=p.chromium.launch();errors=[]
    def setup(context):
        context.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')")
        context.route('https://cs.copart.com/**',lambda r:r.fulfill(content_type='image/png',body=PIXEL))
        page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)));return page
    context=browser.new_context(viewport={'width':1440,'height':1100});page=setup(context)
    field=lambda name:page.locator(f'[data-filter="{name}"]')
    page.goto(BASE);expect(page.locator('#result-total')).to_have_text('9')
    field('make').fill('Tesla');field('model').focus();expect(page.locator('#choices-model [role=option]')).to_have_count(4)
    names=page.locator('#choices-model [role=option]').all_text_contents();assert all('MODEL' in x for x in names),names
    page.locator('#choices-model').get_by_role('option',name='MODEL 3',exact=True).click();expect(page.locator('#result-total')).to_have_text('1')
    expect(page.locator('.auction-date')).to_have_text('Auction Date – 12/3/2026')
    field('model').focus();page.locator('#choices-model').get_by_role('option',name='MODEL S',exact=True).click();expect(page.locator('#result-total')).to_have_text('2')
    expect(page.locator('.auction-date',has_text='Pending')).to_have_count(1)
    page.locator('summary',has_text='Vehicle type & body').click();field('color').focus();expect(page.locator('#choices-color [role=option]')).to_have_count(1);page.locator('#choices-color').get_by_role('option',name='RED',exact=True).click()
    field('model').focus();expect(page.locator('#choices-model [role=option]')).to_have_count(2)
    assert {x.strip('☑☐ ') for x in page.locator('#choices-model [role=option]').all_text_contents()}=={'MODEL 3','MODEL S'}
    expect(field('make_offer')).not_to_be_visible();field('buy_now').check();expect(field('make_offer')).to_be_visible();field('make_offer').check();expect(page.locator('#result-total')).to_have_text('1');field('buy_now').uncheck();expect(field('make_offer')).not_to_be_checked();expect(page.locator('#result-total')).to_have_text('2')
    page.locator('#sort').select_option('price_asc');page.locator('#list-view').click();expect(page.locator('#results')).to_have_class('results-grid list-view')
    card=page.locator('.lot-card[data-lot="70000005"]');watch=card.locator('.watch-button').bounding_box();body=card.locator('.card-body').bounding_box();source=card.locator('.card-footer .lot-link').bounding_box()
    assert abs((watch['x']+watch['width'])-(source['x']+source['width']))<4,(watch,source)
    assert watch['y']<=body['y']+12,(watch,body)
    expected=parse_qs(urlsplit(page.url).query)
    page.goto(BASE+'/saved-searches');page.locator('.site-header nav[aria-label="Main"] a',has_text='Inventory').click();expect(page.locator('#result-total')).to_have_text('2');assert parse_qs(urlsplit(page.url).query)==expected
    state=context.storage_state();state['cookies']=[];context.close()
    context=browser.new_context(storage_state=state,viewport={'width':1440,'height':1100});page=setup(context);field=lambda name:page.locator(f'[data-filter="{name}"]')
    page.goto(BASE);expect(page.locator('#result-total')).to_have_text('2');assert parse_qs(urlsplit(page.url).query)==expected
    page.evaluate("async()=>await Site.api('/api/auth/signup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'lasting-search@example.test',password:'Fixture-only-password-46!'})})")
    page.wait_for_function("async()=>!!(await Site.api('/api/session')).last_search")
    context.close();context=browser.new_context(viewport={'width':1440,'height':1100});page=setup(context);field=lambda name:page.locator(f'[data-filter="{name}"]')
    page.goto(BASE+'/saved-searches');page.evaluate("async()=>await Site.api('/api/auth/signin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'lasting-search@example.test',password:'Fixture-only-password-46!'})})")
    page.goto(BASE);expect(page.locator('#result-total')).to_have_text('2');assert parse_qs(urlsplit(page.url).query)==expected
    page.locator('#filters button[type=reset]').click();expect(page.locator('#result-total')).to_have_text('9')
    field('lot_number').fill('70000007');field('lot_number').press('Tab');expect(page.locator('#result-total')).to_have_text('1');field('model').focus();expect(page.locator('#choices-model [role=option]')).to_have_count(1);expect(page.locator('#choices-model [role=option]')).to_contain_text('MODEL X')
    page.goto(BASE+'/watchlist');page.goto(BASE);expect(field('lot_number')).to_have_value('70000007');expect(page.locator('#result-total')).to_have_text('1')
    for lot in ['70000007','70000001','70000002']:
        page.evaluate("async lot=>{const watch=await Site.api('/api/watchlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lot_id:lot})});await Site.api('/api/daily-auctions/sources/watch/'+watch.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:true})});}",lot)
    page.goto(BASE+'/daily-auctions');expect(page.locator('.daily-auction-card')).to_have_count(3);expect(page.get_by_role('link',name='View on Copart ↗')).to_have_count(3)
    expect(page.locator('#daily-days')).to_contain_text('Pure Sale');expect(page.locator('#daily-days')).to_contain_text('On Reserve');expect(page.locator('#daily-days')).to_contain_text('On Approval');assert 'ON MINIMUM BID' not in page.locator('#daily-days').inner_text()
    for link in page.get_by_role('link',name='View on Copart ↗').all():assert link.get_attribute('href').startswith('https://www.copart.com/lot/');assert link.get_attribute('target')=='_blank'
    page.evaluate("async()=>await Site.api('/api/saved-searches',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:'All inventory fixture',criteria:{}})})");page.goto(BASE+'/saved-searches');page.locator('.saved-search-card',has=page.locator('h2',has_text='All inventory fixture')).get_by_role('link',name='Open results',exact=True).click();expect(page.locator('#result-total')).to_have_text('9');assert 'lot_number' not in parse_qs(urlsplit(page.url).query)
    page.goto(BASE+'/daily-auctions');page.locator('#account-trigger').click();page.locator('#account-menu-preferences').click();page.locator('#use-defaults').click();expect(page.locator('#result-total')).to_have_text('9');assert 'lot_number' not in parse_qs(urlsplit(page.url).query)
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    assert not errors,errors
    print('Tesla typed make and multi-model context, cross-filter choices, nested Make an Offer, auction date/pending, Watch alignment, guest restart/account last-search restoration, explicit Reset, lot-number filtering, daily Copart links and sale-type labels passed.')
    browser.close()
