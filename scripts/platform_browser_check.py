"""Two-account browser checks. Only uses a dedicated slw_test_* fixture database."""
import os,sys,json,base64,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pymongo import MongoClient
from playwright.sync_api import sync_playwright,expect
from notifications import evaluate,dispatch

base=os.getenv('INVENTORY_URL','http://slw-platform-fixture:8000')
uri=os.getenv('FIXTURE_MONGO_URI','mongodb://mongo:27017/slw_test_browser')
client=MongoClient(uri,tz_aware=True);inventory=client.get_default_database();db=client[inventory.name+'_accounts'];lots=inventory.lots
assert inventory.name.startswith('slw_test_')
PASSWORD='Browser-fixture-password-46!';email='browser-a-'+uuid.uuid4().hex[:8]+'@example.test'
PIXEL=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWpUAAAAASUVORK5CYII=')
errors=[]
with sync_playwright() as p:
 browser=p.chromium.launch()
 def page_in(context):
  context.route('https://cs.copart.com/fixture/**',lambda route:route.fulfill(content_type='image/png',body=PIXEL))
  page=context.new_page();page.add_init_script("sessionStorage.setItem('slw.ipAttempted','yes')");page.on('pageerror',lambda e:errors.append(str(e)));return page
 def signup(page,address):
  page.locator('#account-trigger').click();page.locator('#signup-tab').click();page.locator('#auth-email').fill(address);page.locator('#auth-password').fill(PASSWORD);page.locator('#auth-submit').click();expect(page.locator('#account-dialog')).not_to_be_visible();expect(page.locator('#account-trigger')).to_have_text('Account')
 def choose(page,name,text,label):
  field=page.locator(f'#filters [data-filter={name}]');field.fill(text);page.get_by_role('option',name=label,exact=True).click()
 context=browser.new_context(viewport={'width':1440,'height':1000});page=page_in(context);page.goto(base)
 expect(page.locator('#results article')).to_have_count(6)
 expect(page.get_by_text('Lots anyone can bid on',exact=True)).to_have_count(0)
 expect(page.locator('#filters [data-filter=buy_now]').locator('..')).to_contain_text('Buy it Now')
 choose(page,'make','Toyota','TOYOTA');choose(page,'make','Tesla','TESLA')
 expect(page.locator('#status')).to_have_text('3 lots found')
 assert set(json.loads(page.locator('[data-filter=make]').get_attribute('data-selections')))=={'TOYOTA','TESLA'}
 choose(page,'city','Portland','PORTLAND');choose(page,'city','Eugene','EUGENE');choose(page,'city','Seattle','SEATTLE')
 before=page.locator('[data-filter=city]').get_attribute('data-selections');page.get_by_role('button',name='Clear Make',exact=True).click();expect(page.locator('#status')).to_have_text('5 lots found');assert page.locator('[data-filter=city]').get_attribute('data-selections')==before
 choose(page,'make','Toyota','TOYOTA');choose(page,'make','Tesla','TESLA')
 choose(page,'state','Oregon','OR - Oregon');choose(page,'state','Washington','WA - Washington');expect(page.locator('[data-filter=state]')).to_contain_text('')
 assert 'OR - Oregon' in page.locator('[data-filter=state]').input_value()
 page.get_by_role('button',name='Clear Location state',exact=True).click()
 page.locator('[data-filter=state]').fill('Alberta');expect(page.get_by_role('option',name='AB - Alberta - Canada',exact=True)).to_be_visible();page.get_by_role('button',name='Clear Location state',exact=True).click()
 page.locator('#sort').select_option('nearest');page.locator('#query-origin').fill('97218');page.locator('#query-distance').fill('250');page.locator('#query-distance').press('Tab');expect(page.locator('#status')).to_have_text('3 lots found');expect(page.locator('.distance').first).to_contain_text('miles away')
 page.get_by_role('button',name='Clear ZIP code',exact=True).click();expect(page.locator('#status')).to_contain_text('Enter a ZIP')
 assert page.locator('[data-filter=city]').get_attribute('data-selections')==before
 page.locator('#query-origin').fill('00000');page.locator('#query-origin').press('Tab');expect(page.locator('#status')).to_contain_text('not found')
 page.get_by_role('button',name='Clear ZIP code',exact=True).click();page.locator('#sort').select_option('lot');expect(page.locator('#status')).to_have_text('3 lots found')
 page.locator('#page-size').select_option('2');expect(page.locator('#results article')).to_have_count(2)
 text=page.locator('#results .card-body').all_inner_texts();page.locator('#list-view').click();assert page.locator('#results .card-body').all_inner_texts()==text
 page.locator('#next').click();expect(page.locator('#page')).to_contain_text('Page 2 of');page.locator('.vehicle-title').first.click();expect(page.locator('#vehicle-name')).not_to_have_text('Loading vehicle…');expect(page.locator('#photo-position')).to_have_text('1 / 2');page.locator('#photo-next').click();expect(page.locator('#photo-position')).to_have_text('2 / 2');page.locator('#back-search').click();expect(page.locator('#page')).to_contain_text('Page 2 of');expect(page.locator('#list-view')).to_have_attribute('aria-pressed','true')
 signup(page,email)
 page.locator('#open-save').click();page.locator('#search-name').fill('Fixture account watch');page.locator('#save-button').click();expect(page.locator('#saved-status')).to_have_text('Saved Fixture account watch')
 page.locator('#account-trigger').click();page.locator('#account-dialog').get_by_role('link',name='Settings',exact=True).click();expect(page.locator('#account-preferences')).to_be_visible()
 pref=page.locator('#account-preferences');pref.locator('[name=view]').select_option('list');pref.locator('[name=zip]').fill('97218');pref.locator('[name=radius]').fill('250');pref.locator('[name=sort]').select_option('nearest');pref.locator('[name=page_size]').select_option('24');pref.get_by_role('button',name='Save search preferences').click();expect(page.locator('#settings-message')).to_contain_text('saved')
 expect(page.locator('#push-enabled')).not_to_be_checked();page.locator('#push-enabled').check();expect(page.locator('#push-setup')).to_be_visible();topic=page.locator('#ntfy-topic').input_value();assert len(topic)>40
 watch=page.locator('.watch-row').filter(has=page.get_by_text('Fixture account watch',exact=True));watch.get_by_role('checkbox',name='In-app watch for Fixture account watch',exact=True).check();watch.get_by_role('checkbox',name='Push for Fixture account watch',exact=True).check();watch.get_by_role('button',name='Save alerts',exact=True).click();expect(page.locator('#settings-message')).to_contain_text('baseline')
 new=lots.find_one({'_id':'70000001'});new['_id']='70000007';lots.insert_one(new);miss=dict(new);miss['_id']='70000008';miss['make']='FORD';lots.insert_one(miss)
 evaluate(lots,db,inventory.saved_searches);evaluate(lots,db,inventory.saved_searches);assert db.alerts.count_documents({})==1;assert db.deliveries.count_documents({'status':'queued'})==1
 page.goto(base+'/alerts');expect(page.locator('.alert-card')).to_have_count(1);expect(page.locator('#inbox-unread')).to_contain_text('1 unread');page.locator('#read-all').click();expect(page.locator('#inbox-unread')).to_contain_text('0 unread')
 other=browser.new_context(viewport={'width':1200,'height':900});bpage=page_in(other);bpage.goto(base);signup(bpage,'browser-b-'+uuid.uuid4().hex[:8]+'@example.test');bpage.goto(base+'/alerts');expect(bpage.locator('.alert-card')).to_have_count(0)
 same=browser.new_context();samepage=page_in(same);samepage.goto(base);samepage.locator('#account-trigger').click();samepage.locator('#auth-email').fill(email);samepage.locator('#auth-password').fill(PASSWORD);samepage.locator('#auth-submit').click();expect(samepage.locator('#account-dialog')).not_to_be_visible();samepage.goto(base+'/settings');expect(samepage.locator('#account-preferences [name=view]')).to_have_value('list');expect(samepage.locator('#account-preferences [name=zip]')).to_have_value('97218');assert samepage.locator('#ntfy-topic').input_value()==topic
 samepage.locator('#rotate-topic').click();expect(samepage.locator('#push-status')).to_contain_text('rotated');assert samepage.locator('#ntfy-topic').input_value()!=topic
 samepage.locator('#disable-push').click();expect(samepage.locator('#push-enabled')).not_to_be_checked();assert db.deliveries.count_documents({'status':'cancelled'})==1
 guest=browser.new_context();gpage=page_in(guest);gpage.goto(base);gpage.locator('#account-trigger').click();gpage.locator('#preferences-open').click();gpage.locator('#preferences-form [name=view]').select_option('list');gpage.locator('#preferences-form').get_by_role('button',name='Save defaults',exact=True).click();expect(gpage.locator('#preferences-status')).to_contain_text('browser session');gpage.locator('[data-close=preferences-dialog]').click();gpage.goto(base);expect(gpage.locator('#list-view')).to_have_attribute('aria-pressed','true')
 assert not errors,errors
 browser.close()
client.close()
print('Platform Chromium: multi-select, state labels, per-field clears, radius, grid/list parity, detail return, two-account ownership, preferences, alerts, topic rotation and opt-out passed')
