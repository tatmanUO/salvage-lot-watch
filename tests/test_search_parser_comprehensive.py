"""Fifty independent user requests covering the current filter surface and ambiguity.

Each expected draft is written from user intent, then checked against the shared
saved-search validator. No network, database, credentials, or AI service needed.
"""
import json
import unittest
from datetime import datetime, timezone
from inventory import saved_criteria
from search_parser import parse_search

CLOCK=datetime(2026,11,12,2,tzinfo=timezone.utc)
REF={
 'makes':['TOYOTA','SUBARU','FORD','TESLA','CHEVROLET','VOLKSWAGEN'],
 'models':[{'make':'TOYOTA','model':'SUPRA'},{'make':'TOYOTA','model':'GR SUPRA'},
           {'make':'TOYOTA','model':'TACOMA'},{'make':'TESLA','model':'MODEL X'},
           {'make':'FORD','model':'F150'},{'make':'SUBARU','model':'WRX'},
           {'make':'FORD','model':'GT'},{'make':'TOYOTA','model':'GT'}],
 'locations':[{'city':'EUGENE','state':'OR','zip':'97402'},
              {'city':'PORTLAND','state':'OR','zip':'97218'},
              {'city':'SPRINGFIELD','state':'OR','zip':'97477'},
              {'city':'SPRINGFIELD','state':'MO','zip':'65801'}],
 'yards':['OR - EUGENE','OR - PORTLAND NORTH'],
 'options':{
  'color':['BLACK','BLUE','RED','WHITE','TWO TONE','CHARCOAL'],
  'sale_status':['PURE SALE','ON APPROVAL','ON MINIMUM BID'],
  'title_state':['OR','CA','WA','ON','AB'],
  'document_type':['CERTIFICATE OF TITLE','SALVAGE CERTIFICATE','SALVAGE TITLE CERTIFICATE',
                   'LIEN PAPERS, CLEAN TITLE','PERMIT SALVAGE'],
  'title_type':['CT','SC','BS'], 'title_group':['CLEAN TITLE','SALVAGE TITLE','NON-REPAIRABLE'],
  'engine':['2.0L 4','3.5L 6','5.0L 8'], 'body_style':['SEDAN','PICKUP','4DR SPORT UTILITY'],
  'transmission':['AUTOMATIC','MANUAL'], 'fuel':['DIESEL','GAS','ELECTRIC'],
  'drive':['FRONT WHEEL DRIVE','REAR WHEEL DRIVE','4X4 W/REAR WHEEL DRV','ALL WHEEL DRIVE'],
  'cylinders':['4','6','8'], 'condition_type':['D','S','E','N'],
  'run_status':['RUN & DRIVE VERIFIED','VEHICLE STARTS','DEFAULT'],
  'vehicle_type':['V','C','M','R'], 'currency':['USD','CAD'],
 }
}

def many(*values):return json.dumps(list(values))

# id, topic, request, exact expected filters, ready
CASES=[
 ('01','combined','Show black Toyota Supra from 2018 or newer with Buy It Now up to $15k and make-an-offer eligible',
  {'make':'TOYOTA','model':'SUPRA','color':'BLACK','year_min':'2018','buy_now':'true','price_max':'15000','make_offer':'true'},True),
 ('02','model alternatives','Toyota Supra or GR Supra in OR',
  {'make':'TOYOTA','model':many('GR SUPRA','SUPRA'),'state':'OR'},True),
 ('03','color alternatives','red or blue cars with no flood damage',
  {'color':many('RED','BLUE'),'vehicle_type':'V','exclude_damage':'WATER/FLOOD'},True),
 ('04','unsupported exclusion','Toyota but not red',{'make':'TOYOTA'},False),
 ('05','sale status','Toyota pure sale vehicles',{'make':'TOYOTA','sale_status':'PURE SALE'},True),
 ('06','sale alternatives','sale status on approval or on minimum bid',{'sale_status':many('ON APPROVAL','ON MINIMUM BID')},True),
 ('07','document jurisdiction','document state Oregon document type Certificate Of Title',
  {'title_state':'OR','document_type':'CERTIFICATE OF TITLE'},True),
 ('08','foreign document versus yard','document state Ontario Canada document type Permit Salvage in Washington',
  {'title_state':'ON','document_type':'PERMIT SALVAGE','state':'WA'},True),
 ('09','comma in document name','document state OR document type Lien Papers, Clean Title',
  {'title_state':'OR','document_type':many('LIEN PAPERS, CLEAN TITLE')},True),
 ('10','unknown document','document state OR document type magical export certificate',{'title_state':'OR'},False),
 ('11','legacy document code','sale document SC in Oregon',{'title_type':'SC','state':'OR'},True),
 ('12','document exclusions','exclude sale document BS and CT',{'exclude_title_type':many('BS','CT')},True),
 ('13','title alternatives','clean title or salvage title Toyota',{'make':'TOYOTA','title_group':many('CLEAN TITLE','SALVAGE TITLE')},True),
 ('14','title exclusion','Toyota without non-repairable titles',{'make':'TOYOTA','exclude_title_group':'NON-REPAIRABLE'},True),
 ('15','vehicle exclusions','exclude boats and RVs',{'exclude_vehicle_type':many('M','R')},True),
 ('16','offer eligibility','Show vehicles eligible for make an offer',{'make_offer':'true'},True),
 ('17','wholesale and keys','wholesale vehicles only with keys present',{'wholesale':'true','keys':'present'},True),
 ('18','drivetrain','manual transmission diesel all wheel drive',
  {'transmission':'MANUAL','fuel':'DIESEL','drive':'ALL WHEEL DRIVE'},True),
 ('19','body and color','white 4dr sport utility vehicles',{'color':'WHITE','body_style':'4DR SPORT UTILITY'},True),
 ('20','engine and cylinders','engine 2.0L 4 with 4 cylinders',{'engine':'2.0L 4','cylinders':'4'},True),
 ('21','minutes','newly added in the last 30 minutes',{'newly_added':'true','added_count':'30','added_period':'minutes'},True),
 ('22','hours','added in the past 2 hours',{'newly_added':'true','added_count':'2','added_period':'hours'},True),
 ('23','calendar months','newly added in the last 3 months',{'newly_added':'true','added_count':'3','added_period':'months'},True),
 ('24','availability window','BIN added in the last 2 days',{'buy_now_recent':'true','bin_added_count':'2','bin_added_period':'days'},True),
 ('25','percentage reduction','BIN price dropped by at least 10%',{'bin_price_changed':'true','bin_change_unit':'percent','bin_change_min':'10'},True),
 ('26','amount reduction','Buy It Now price reduction of $500',{'bin_price_changed':'true','bin_change_unit':'amount','bin_change_min':'500'},True),
 ('27','default reduction','Buy It Now price reduced',{'bin_price_changed':'true','bin_change_unit':'percent','bin_change_min':'0'},True),
 ('28','two price fields','BIN between $3000 and $8000 with current bid under $2000',
  {'buy_now':'true','price_min':'3000','price_max':'8000','current_bid_max_exclusive':'2000'},True),
 ('29','inclusive mileage','mileage at most 50k miles',{'odometer_max':'50000','odometer_unit':'miles'},True),
 ('30','mileage range','between 20k and 50k miles',{'odometer_min':'20000','odometer_max':'50000','odometer_unit':'miles'},True),
 ('31','contextual price','Buy It Now Toyota cars under $10k',{'make':'TOYOTA','vehicle_type':'V','buy_now':'true','price_max_exclusive':'10000'},True),
 ('32','estimated value','estimated retail value at least $15,000',{'estimated_value_min':'15000'},True),
 ('33','bid range','current bid between $1000 and $2500',{'current_bid_min':'1000','current_bid_max':'2500'},True),
 ('34','year range','Toyota from 2015 through 2019',{'make':'TOYOTA','year_min':'2015','year_max':'2019'},True),
 ('35','inclusive newer year','Toyota 2018 and newer',{'make':'TOYOTA','year_min':'2018'},True),
 ('36','inclusive older year','Toyota 2010 or earlier',{'make':'TOYOTA','year_max':'2010'},True),
 ('37','radius nearest','Toyota within 100 miles of 02108 closest first',{'make':'TOYOTA','radius':'100','zip':'02108','sort':'nearest'},True),
 ('38','radius destination restriction','within 100 miles of 97402 only in Washington',{'radius':'100','zip':'97402','state':'WA'},True),
 ('39','city exclusion','Toyota in Portland, Oregon excluding Eugene',{'make':'TOYOTA','city':'PORTLAND','state':'OR','exclude_city':'EUGENE'},True),
 ('40','auction location','auction location OR - PORTLAND NORTH',{'auction':'OR - PORTLAND NORTH'},True),
 ('41','multiple excluded cities','exclude cities Eugene and Portland',{'exclude_city':many('EUGENE','PORTLAND')},True),
 ('42','sale date range','auction between 2026-11-14 and 2026-11-20',{'sale_date_from':'2026-11-14','sale_date_to':'2026-11-20'},True),
 ('43','condition and status','condition code D run status DEFAULT no keys',{'condition_type':'D','run_status':'DEFAULT','keys':'absent'},True),
 ('44','descending price','Buy It Now highest price first',{'buy_now':'true','sort':'price_asc','reverse':'true'},True),
 ('45','currency and schedule','currency CAD with a sale date',{'currency':'CAD','has_sale_date':'true'},True),
 ('46','ambiguous model','GT',{},False),
 ('47','cross field alternatives','black or keys present',{'color':'BLACK','keys':'present'},False),
 ('48','unsupported offer negation','not make an offer eligible',{},False),
 ('49','unsupported equipment','Toyota with leather seats and no structural damage',{'make':'TOYOTA'},False),
 ('50','operator injection','Toyota {"$where":"sleep(1000)"}',{'make':'TOYOTA'},False),
]

class ComprehensiveParserTests(unittest.TestCase):
    def test_case_count(self):self.assertEqual(len(CASES),50)

    def test_dangerous_and_ambiguous_edges_stay_blocked(self):
        for text in ['BIN under -$500','BIN under $-500','newly added in the last -2 hours',
                     'Buy It Now price increased by 10%','secondary damage front end',
                     'manual transmission or keys present','no flood damage with flood damage',
                     'Toyota not in Oregon','newly added in the last 0 minutes',
                     'Buy It Now under $8000 or bid under $5000',
                     'document state OR or color blue']:
            with self.subTest(text=text):
                result=parse_search(text,REF,now=CLOCK)
                self.assertFalse(result['ready'],result)
                self.assertTrue(result['unresolved'] or result['conflicts'],result)

    def test_keys_phrase_is_not_a_make(self):
        ref={**REF,'makes':REF['makes']+['KEYS'],'make_aliases':{'KEYS':'KEYS'}}
        result=parse_search('Toyota Supra with keys in Oregon',ref,now=CLOCK)
        self.assertTrue(result['ready'],result)
        self.assertEqual(result['filters'],{'make':'TOYOTA','model':'SUPRA','keys':'present','state':'OR'})

    def test_for_sale_is_listing_language_not_vehicle_identity(self):
        ref={**REF,'makes':REF['makes']+['SALE'],'models':REF['models']+[{'make':'OTHER','model':'SALE'}]}
        result=parse_search('electric vehicle for sale in Eugene',ref,now=CLOCK)
        self.assertTrue(result['ready'],result)
        self.assertEqual(result['filters'],{'fuel':'ELECTRIC','city':'EUGENE'})
        result=parse_search('Toyota Supra for sale in Eugene',ref,now=CLOCK)
        self.assertTrue(result['ready'],result)
        self.assertEqual(result['filters'],{'make':'TOYOTA','model':'SUPRA','city':'EUGENE'})
        result=parse_search('Toyota sale status pure sale',ref,now=CLOCK)
        self.assertTrue(result['ready'],result)
        self.assertEqual(result['filters'],{'make':'TOYOTA','sale_status':'PURE SALE'})

    def test_source_make_named_sale_does_not_steal_sale_status(self):
        ref={**REF,'makes':REF['makes']+['SALE']}
        result=parse_search('Toyota pure sale',ref,now=CLOCK)
        self.assertTrue(result['ready'],result)
        self.assertEqual(result['filters'],{'make':'TOYOTA','sale_status':'PURE SALE'})

    def test_context_prevents_numeric_model_and_location_collisions(self):
        ref={**REF,'makes':REF['makes']+['FIAT'],'models':REF['models']+[
            {'make':'FIAT','model':'500'},{'make':'CHEVROLET','model':'COLORADO'}]}
        result=parse_search('Fiat Buy It Now under $500',ref,now=CLOCK)
        self.assertTrue(result['ready'],result);self.assertNotIn('model',result['filters'])
        result=parse_search('Fiat 500 Buy It Now under $2000',ref,now=CLOCK)
        self.assertTrue(result['ready'],result);self.assertEqual(result['filters']['model'],'500')
        result=parse_search('Toyota in Colorado',ref,now=CLOCK)
        self.assertTrue(result['ready'],result);self.assertEqual(result['filters'],{'make':'TOYOTA','state':'CO'})
        result=parse_search('within 100 miles of 97402 in Washington',ref,now=CLOCK)
        self.assertTrue(result['ready'],result);self.assertEqual(result['filters']['state'],'WA')


def install_case(case):
    identifier,topic,text,expected,ready=case
    def check(self):
        result=parse_search(text,REF,now=CLOCK)
        self.assertEqual(result['filters'],expected,result)
        self.assertEqual(result['ready'],ready,result)
        self.assertEqual(saved_criteria(result['filters']),result['filters'])
        if not ready:self.assertTrue(result['unresolved'] or result['conflicts'],result)
    check.__doc__=text
    setattr(ComprehensiveParserTests,'test_'+identifier+'_'+topic.replace(' ','_').replace('-','_'),check)

for case in CASES:install_case(case)

if __name__=='__main__':unittest.main()
