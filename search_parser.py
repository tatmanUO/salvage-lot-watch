"""Deterministic search drafts. No Flask, database, network or query execution.

Precedence: cross-field OR guard; specific identity; typed amounts; years; location; supported categorical phrases; sort/dates; residual restrictions.
Unknown words are never silently discarded. See README for grammar and aliases.
"""
import json
import re
import unicodedata
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from vehicle_variants import ALIASES, VARIANTS
from locations import US, CANADA

MAX_TEXT = 1200
TIMEZONE = 'America/Los_Angeles'


def normalize(value):
    value=unicodedata.normalize('NFKC',value).lower()
    value=re.sub(r'(?<=\d),(?=\d{3}\b)','',value)
    value=re.sub(r'\$\s*[-−]\s*(?=\d)','$negative ',value)
    value=re.sub(r'(\b(?:under|below|over|above|between|than|least|most|last|past|within|by|of)\s+)[-−]\s*(?=\$?\d)',r'\1negative ',value)
    value=value.replace('–','-').replace('—','-').replace('-',' ')
    return re.sub(r'\s+',' ',value).strip()


def pack(values):
    values=list(dict.fromkeys(values))
    return values[0] if len(values)==1 and ',' not in values[0] else json.dumps(values)


def amount(value):
    value=value.replace('$','').strip().lower()
    return Decimal(value.rstrip('k'))*(1000 if value.endswith('k') else 1)


class Draft:
    def __init__(self,text,reference,clock):
        self.text=re.sub(r'\b(?:bin|buy now)\b','buy it now',normalize(text))
        # A generic listing phrase must not select a feed make/model named SALE.
        self.text=re.sub(r'\bfor sale\b',' ',self.text);self.remaining=self.text
        self.reference=reference;self.clock=clock
        self.filters={};self.interpretations=[];self.unresolved=[];self.conflicts=[]

    def take(self,match):
        a,b=match.span();self.remaining=self.remaining[:a]+' '*(b-a)+self.remaining[b:]

    def matches(self,pattern):
        return list(re.finditer(pattern,self.remaining))

    def put(self,key,value,description=None):
        value=str(value)
        if key in self.filters and self.filters[key]!=value:
            self.conflicts.append(f'Conflicting {key}: {self.filters[key]} versus {value}.')
        else:self.filters[key]=value
        if description:self.interpretations.append(description)

    def issue(self,phrase,message,options=None):
        item={'phrase':phrase,'message':message}
        if options:item['options']=options
        self.unresolved.append(item)


def identities(d):
    # Longest phrases win, with curated variants checked alongside feed models.
    candidates=[]
    for code,aliases in ALIASES.items():
        for alias in aliases:candidates.append((normalize(alias),'variant',code,None))
    for item in d.reference.get('models',[]):
        for alias in [item['model'],*item.get('aliases',[])]:
            if len(normalize(alias))<2:continue
            candidates.append((normalize(alias),'model',item['model'],item['make']))
    found=[]
    for alias,key,value,make in sorted(set(candidates),key=lambda x:(-len(x[0]),x[0])):
        if alias not in d.remaining:continue
        for m in d.matches(r'\b'+re.escape(alias)+r'\b'):
            before=d.text[:m.start()]
            if alias.isdigit():
                named=bool(make and re.search(r'\b'+re.escape(normalize(make))+r'\s+(?:model\s+)?$',before)) or bool(re.search(r'\bmodel\s+$',before))
                if not named:continue
            geographic=alias in {normalize(x) for x in [*US.values(),*CANADA.values(),*(p['city'] for p in d.reference.get('locations',[]))]}
            if geographic and re.search(r'\b(?:in|near|from|of)\s+$',before):continue
            # A model shared across makes is deliberately unresolved unless the
            # sentence supplies a make. No arbitrary first match wins.
            competing={x['make'] for x in d.reference.get('models',[]) if normalize(x['model'])==alias}
            explicit=[x for x in d.reference.get('makes',[]) if normalize(x) in d.text and re.search(r'\b'+re.escape(normalize(x))+r'\b',d.text)]
            if key=='model' and len(competing)>1 and not set(explicit)&competing:
                d.issue(m.group(), 'Model name belongs to more than one make. Choose a make.', sorted(competing));d.take(m);continue
            if key=='model' and explicit and make not in explicit:continue
            found.append((key,value,make));d.take(m)
    for key in ('variant','model'):
        values=[v for k,v,_ in found if k==key]
        if values:d.put(key,pack(values),f'{key.capitalize()}: '+', '.join(VARIANTS[v][0] if key=='variant' else v for v in dict.fromkeys(values)))
    makes=[]
    from vehicle_names import name_key
    makes_by_key={}
    for value in d.reference.get('makes',[]):makes_by_key.setdefault(name_key(value),value)
    for alias,make in {**{normalize(raw):name for raw,name in d.reference.get('make_aliases',{}).items()},**{'suburu':'SUBARU','chevy':'CHEVROLET','vw':'VOLKSWAGEN','mercedes benz':'MERCEDES-BENZ'}}.items():
        make=makes_by_key.get(name_key(make),make)
        if make not in d.reference.get('makes',[]):continue
        if alias not in d.remaining:continue
        for m in d.matches(r'\b'+re.escape(alias)+r'\b'):makes.append(make);d.take(m)
    for make in sorted(d.reference.get('makes',[]),key=len,reverse=True):
        if normalize(make) not in d.remaining:continue
        for m in d.matches(r'\b'+re.escape(normalize(make))+r'\b'):makes.append(make);d.take(m)
    makes.extend(make for _,_,make in found if make)
    for _,value,_ in found:
        if value in VARIANTS:makes.append(VARIANTS[value][1]['make'])
    if makes:d.put('make',pack(makes),'Make: '+', '.join(dict.fromkeys(makes)))
    if any(k=='variant' for k,_,_ in found) and any(k=='model' for k,_,_ in found):
        d.issue('vehicle alternatives','Variant and model alternatives need review; they cannot be combined as a cross-field OR.')


def years(d):
    for m in d.matches(r'\b(?:from\s+)?(19\d{2}|20\d{2})\s*(?:to|through| )\s*(19\d{2}|20\d{2})\b'):
        d.put('year_min',m[1]);d.put('year_max',m[2],f'Years {m[1]}–{m[2]}, inclusive.');d.take(m)
    for m in d.matches(r'\b(?:from\s+)?(19\d{2}|20\d{2})\s+(?:(?:or|and)\s+)?(newer|older|later|earlier)\b'):
        d.put('year_min' if m[2] in ('newer','later') else 'year_max',m[1],f'Year {m[1]} or {m[2]} (inclusive).');d.take(m)
    for m in d.matches(r'\b(after|before)\s+(19\d{2}|20\d{2})\b'):
        d.put('year_min' if m[1]=='after' else 'year_max',int(m[2])+(1 if m[1]=='after' else -1),f'{m[1].capitalize()} model year {m[2]} (exclusive).');d.take(m)
    for m in d.matches(r'\b(19\d{2}|20\d{2})\b'):
        before=d.text[:m.start()];after=d.text[m.end():]
        if re.search(r'(?:\$|under |below |up to |at least |over |between )$',before) or re.match(r'\s*(?:miles|mi|km|k)\b',after):continue
        d.put('year_min',m[1]);d.put('year_max',m[1],f'Model year {m[1]}.');d.take(m)


def locations(d):
    places=d.reference.get('locations',[])
    city_names=sorted({normalize(p['city']) for p in places},key=len,reverse=True)
    states={normalize(v):k for k,v in {**US,**CANADA}.items()}
    states.update({k.lower():k for k in {**US,**CANADA}})
    destination_states=[]
    for name,code in sorted(states.items(),key=lambda x:-len(x[0])):
        for match in d.matches(r'\b(?:only in|limit to|yard state)\s+'+re.escape(name)+r'\b'):
            destination_states.append(code);d.take(match)
    radius=d.matches(r'\bwithin\s+(\d+)\s+miles?\s+(?:of|from)\s+')
    radius_end=radius[0].end() if radius else None
    if len(radius)>1:d.issue('radius','Use one origin and one radius per search.')
    if radius:d.put('radius',radius[0][1],f'Radius: {radius[0][1]} miles, inclusive (approximate straight-line distance).');d.take(radius[0])
    # Prefer a full yard name over a city fragment.
    for yard in sorted(d.reference.get('yards',[]),key=len,reverse=True):
        for m in d.matches(r'\b(?:yard\s+)'+re.escape(normalize(yard))+r'\b'):
            if radius:d.issue(m.group(),'For a radius use a ZIP or city and state; an exact yard cannot be a radius origin.')
            else:d.put('auction',yard,f'Exact yard: {yard}.')
            d.take(m)
    chosen_states=[]
    for name,code in sorted(states.items(),key=lambda x:-len(x[0])):
        if len(name)==2:continue
        for m in d.matches(r'\b'+re.escape(name)+r'\b'):chosen_states.append(code);d.take(m)
    # Abbreviations require location context so "or" is not mistaken for Oregon.
    codes='|'.join(k.lower() for k in {**US,**CANADA})
    for m in d.matches(r'\bin\s+((?:'+codes+r')(?:\s+or\s+(?:'+codes+r'))*)\b'):
        chosen_states.extend(re.findall(r'\b(?:'+codes+r')\b',m[1])[::2] if ' or ' in m[1] else [m[1]])
        d.take(m)
    city_matches=[]
    for city in city_names:
        for m in d.matches(r'\b'+re.escape(city)+r'\b'):
            city_matches.append((city,m));d.take(m)
            suffix=d.remaining[m.end():]
            state_match=re.match(r'\s*,?\s*('+codes+r')\b',suffix)
            if state_match:chosen_states.append(state_match[1]);a=m.end();d.remaining=d.remaining[:a]+' '*state_match.end()+d.remaining[a+state_match.end():]
    chosen_states=list(dict.fromkeys(s.upper() for s in chosen_states))
    zip_matches=d.matches(r'\b(?:zip(?: code)?|near|in)\s+(\d{5})\b')
    if radius:
        origin=re.match(r'\s*(\d{5})\b',d.remaining[radius_end:])
        if origin:
            zip_matches=[next(re.finditer(r'\b'+origin[1]+r'\b',d.remaining[radius_end:]))]
            # Convert the origin match to absolute positions for consumption.
            zip_matches=[re.compile(r'\b'+origin[1]+r'\b').search(d.remaining,radius_end)]
    if len(zip_matches)>1:d.issue('ZIP codes','Choose a single origin ZIP.')
    if zip_matches:
        code=re.search(r'\d{5}',zip_matches[0].group()).group();d.put('zip',code,'US ZIP: '+code);d.take(zip_matches[0])
    city_values=[];resolved=[]
    for city,m in city_matches:
        options=[p for p in places if normalize(p['city'])==city and (not chosen_states or p['state'] in chosen_states)]
        regions={(p['city'],p['state']) for p in options}
        if len(regions)!=1:
            d.issue(city,'Choose which city and state you mean.',[f'{c}, {s}' for c,s in sorted(regions)] or ['No matching inventory yard']);continue
        city_values.append(next(iter(regions))[0]);resolved.extend(options)
    if radius:
        if not zip_matches and resolved:
            zips=sorted({p.get('zip') for p in resolved if re.fullmatch(r'\d{5}',p.get('zip') or '')})
            if len(zips)==1:d.put('zip',zips[0],f'Radius origin uses yard ZIP {zips[0]} for '+', '.join(city_values)+'.')
            else:d.issue('radius origin','Choose an origin ZIP; this place has multiple or missing yard ZIPs.',zips)
        # State is origin disambiguation only. Radius crosses state lines.
        if zip_matches:destination_states.extend(chosen_states)
        if destination_states:d.put('state',pack(destination_states),'Restrict yards to '+', '.join(destination_states)+'.')
        else:d.interpretations.append('Radius crosses state lines; no exact city/state restriction is applied.')
        if not d.filters.get('zip'):d.issue('radius','A US origin ZIP or unambiguous inventory city is required.')
    else:
        if city_values:d.put('city',pack(city_values),'Exact yard city: '+', '.join(city_values)+'.')
        if chosen_states or destination_states:d.put('state',pack(chosen_states+destination_states),'Yard state: '+', '.join(chosen_states)+'.')
        if len(set(city_values))>1 and len(chosen_states)>1:d.issue('locations','Multiple city/state pairs need review; independent city/state lists could include unintended pairs.')


NUMBER=r'\$?\d+(?:\.\d+)?k?'
BOUND=r'(?:under|below|less than|up to|at most|at least|over|above|more than)'
TYPES={'buy it now':'price','current bid':'current_bid','bid':'current_bid','estimated retail value':'estimated_value','retail value':'estimated_value','estimated value':'estimated_value','odometer':'odometer','mileage':'odometer'}


def amounts(d):
    # Explicit price types bind to adjacent bounds before standalone amounts.
    types='|'.join(sorted(map(re.escape,TYPES),key=len,reverse=True))
    patterns=[r'\b(?P<kind>'+types+r')\s+(?P<op>'+BOUND+r')\s+(?P<num>'+NUMBER+r')(?:\s*(?P<unit>miles|mi|kilometers|km))?\b',
              r'\b(?P<op>'+BOUND+r')\s+(?P<num>'+NUMBER+r')\s*(?P<unit>miles|mi|kilometers|km)\b',
              r'\b(?P<op>'+BOUND+r')\s+(?P<num>'+NUMBER+r')\s+(?P<kind>'+types+r')\b']
    def apply(m):
        g=m.groupdict();kind=TYPES.get(g.get('kind')) or ('odometer' if g.get('unit') else None)
        if not kind:d.issue(m.group(),'Choose a price field: Buy It Now, current bid, or estimated retail value.');return
        unit=g.get('unit')
        if kind=='odometer':
            if unit not in ('miles','mi'):d.issue(m.group(),'Specify miles. Kilometer conversion and unspecified odometer units are unsupported.');return
            d.put('odometer_unit','miles','Odometer miles; US lots only, source odometer is not a verified mileage guarantee.')
        op=g['op'];suffix={'under':'max_exclusive','below':'max_exclusive','less than':'max_exclusive','up to':'max','at most':'max','at least':'min','over':'min_exclusive','above':'min_exclusive','more than':'min_exclusive'}[op]
        d.put(kind+'_'+suffix,format(amount(g['num']),'f'),f'{kind.replace("_"," ")}: {op} {amount(g["num"])}'+(' miles.' if kind=='odometer' else ' in listed currency.'))
        if kind=='price':d.put('buy_now','true')
    for pattern in patterns:
        for m in d.matches(pattern):apply(m);d.take(m)
    for m in d.matches(r'\b(?:(?P<kind>'+types+r')\s+)?between\s+(?P<low>'+NUMBER+r')\s+and\s+(?P<high>'+NUMBER+r')(?:\s*(?P<unit>miles|mi|kilometers|km))?\b'):
        kind=TYPES.get(m['kind']) or ('odometer' if m['unit'] else None)
        if not kind:d.issue(m.group(),'Choose which price field the range applies to.')
        elif kind=='odometer' and m['unit'] not in ('miles','mi'):d.issue(m.group(),'Specify miles; kilometer conversion is unsupported.')
        else:
            d.put(kind+'_min',format(amount(m['low']),'f'));d.put(kind+'_max',format(amount(m['high']),'f'),f'{kind}: inclusive range {amount(m["low"])}–{amount(m["high"])}.')
            if kind=='odometer':d.put('odometer_unit','miles')
            if kind=='price':d.put('buy_now','true')
        d.take(m)
    monetary={field for label,field in TYPES.items() if field!='odometer' and re.search(r'\b'+re.escape(label)+r'\b',d.text)}
    for m in d.matches(r'\b(?P<op>'+BOUND+r')\s+(?P<num>'+NUMBER+r')\b'):
        if len(monetary)==1:
            kind=next(iter(monetary));suffix={'under':'max_exclusive','below':'max_exclusive','less than':'max_exclusive','up to':'max','at most':'max','at least':'min','over':'min_exclusive','above':'min_exclusive','more than':'min_exclusive'}[m['op']]
            d.put(kind+'_'+suffix,format(amount(m['num']),'f'),'Amount applies to the explicitly named '+kind.replace('_',' ')+'.')
            if kind=='price':d.put('buy_now','true')
        else:d.issue(m.group(),'Choose a price field: Buy It Now, current bid, or estimated retail value.')
        d.take(m)


# Natural aliases resolve only to actual feed values; unavailable aliases warn.
CATEGORIES={
 'damage':{'rear':'REAR END','rear end':'REAR END','side':'SIDE','front':'FRONT END','front end':'FRONT END','flood':'WATER/FLOOD','water damage':'WATER/FLOOD','hail':'HAIL','mechanical':'MECHANICAL','rollover':'ROLLOVER','burn':'BURN'},
 'fuel':{'electric':'ELECTRIC','gas':'GAS','gasoline':'GAS','diesel':'DIESEL'},
 'title_group':{'clean title':'CLEAN TITLE','salvage title':'SALVAGE TITLE','nonrepairable':'NON-REPAIRABLE','non repairable':'NON-REPAIRABLE'},
 'vehicle_type':{'cars':'V','car':'V','automobiles':'V','motorcycles':'C','motorcycle':'C','boats':'M','rvs':'R'},
 'run_status':{'run and drive':'RUN & DRIVE VERIFIED','runs and drives':'RUN & DRIVE VERIFIED','run & drive':'RUN & DRIVE VERIFIED','vehicle starts':'VEHICLE STARTS'},
 'transmission':{'automatic':'AUTOMATIC','manual transmission':'MANUAL'},
}


NEGATIVE=r'(?:no|not|exclude|excluding|without)'
EXCLUSION_FIELDS={'damage':'exclude_damage','title_type':'exclude_title_type',
                  'title_group':'exclude_title_group','vehicle_type':'exclude_vehicle_type','city':'exclude_city'}


def source_aliases(d,field):
    aliases={normalize(value):value for value in d.reference.get('options',{}).get(field,[])}
    if field=='title_state':
        for code in d.reference.get('options',{}).get(field,[]):
            name={**US,**CANADA}.get(code)
            if name:
                aliases[normalize(name)]=code
                aliases[normalize(code+' '+name)]=code
                if code in CANADA:
                    aliases[normalize(name+' Canada')]=code
                    aliases[normalize(code+' '+name+' Canada')]=code
    return aliases


def choice_pattern(aliases):
    return '|'.join(re.escape(alias) for alias in sorted(aliases,key=lambda value:(-len(value),value)))


def take_choices(d,field,aliases,*,prefix=None):
    # A literal substring check avoids compiling patterns for absent feed values.
    aliases={alias:value for alias,value in aliases.items() if alias in d.remaining}
    if not aliases:return
    options=choice_pattern(aliases)
    chain=r'(?:'+options+r')(?:\s*(?:,|and|or)\s*(?:'+options+r'))*'
    pattern=r'\b(?P<negative>'+NEGATIVE+r'\s+)?'+(prefix+r'\s*[:=]?\s+' if prefix else '')+r'(?P<values>'+chain+r')\b'
    positive=[];negative=[]
    for match in d.matches(pattern):
        values=[aliases[value.group()] for value in re.finditer(r'(?<!\w)(?:'+options+r')(?!\w)',match['values'])]
        if match['negative']:
            if field in EXCLUSION_FIELDS:negative.extend(values)
            else:d.issue(match.group(),'This exclusion is not supported by the filter schema.')
        else:positive.extend(values)
        d.take(match)
    if positive:d.put(field,pack(positive),field.replace('_',' ').capitalize()+': '+', '.join(dict.fromkeys(positive))+'.')
    if negative:d.put(EXCLUSION_FIELDS[field],pack(negative),'Exclude '+field.replace('_',' ')+': '+', '.join(dict.fromkeys(negative))+'.')


def key_status(d):
    for m in d.matches(r'\b(keys? present|has keys(?: present)?|with keys(?: present)?|no keys|keys? absent|keys? unknown)\b'):
        key='unknown' if 'unknown' in m.group() else 'absent' if 'no ' in m.group() or 'absent' in m.group() else 'present'
        d.put('keys',key,'Keys: '+key+(' (source is missing or not YES/NO).' if key=='unknown' else ' (explicit source YES/NO).'));d.take(m)


def categories(d):
    for field,aliases in CATEGORIES.items():
        values=dict(aliases)
        if field=='transmission':values['manual']='MANUAL'
        if field=='damage':
            values={alias+suffix:value for alias,value in aliases.items() for suffix in ('',' damage')}
        if field=='title_group':
            values.update({alias+'s':value for alias,value in aliases.items() if alias.endswith('title')})
            values.update({'non repairable title':'NON-REPAIRABLE','non repairable titles':'NON-REPAIRABLE'})
        take_choices(d,field,values)
    # Bare source descriptions are only recognized for fields with distinct names.
    for field in ('color','sale_status','body_style','drive'):
        aliases=source_aliases(d,field)
        if field=='drive':
            for alias,value in {'awd':'ALL WHEEL DRIVE','fwd':'FRONT WHEEL DRIVE','rwd':'REAR WHEEL DRIVE'}.items():
                if value in aliases.values():aliases[alias]=value
        take_choices(d,field,aliases)
    for m in d.matches(r'\b(?P<negative>'+NEGATIVE+r'\s+)?buy it now(?:\s+available)?\b'):
        if m['negative']:d.issue(m.group(),'Excluding Buy It Now is not supported by the current filter.')
        else:d.put('buy_now','true','Buy It Now available: fixed source price greater than zero.')
        d.take(m)
    for m in d.matches(r'\b(?:(?:only )?(?:(?:lots|items|vehicles) )?with (?:a )?sale dates?|has (?:a )?sale date|scheduled auctions?|dated auctions?)\b'):
        d.put('has_sale_date','true');d.take(m)


def explicit_source_fields(d):
    labels={'engine':'engine','body style':'body_style','transmission':'transmission','fuel type':'fuel','drive train':'drive',
            'drivetrain':'drive','cylinders':'cylinders','condition code':'condition_type','sale document':'title_type',
            'document state':'title_state','document type':'document_type','color':'color','colour':'color',
            'sale status':'sale_status','run status':'run_status','currency':'currency','auction location':'auction',
            'auction':'auction','primary damage':'damage','vehicle type':'vehicle_type','vehicle title type':'title_group'}
    for label,field in sorted(labels.items(),key=lambda x:-len(x[0])):
        if label not in d.remaining:continue
        aliases=source_aliases(d,field)
        if field=='auction':aliases={normalize(value):value for value in d.reference.get('yards',[])}
        take_choices(d,field,aliases,prefix=re.escape(label))
    for match in d.matches(r'\b(\d{1,2})\s+cylinders?\b'):
        d.put('cylinders',match[1],'Cylinders: '+match[1]+'.');d.take(match)
    for match in d.matches(r'\b(?P<negative>'+NEGATIVE+r'\s+)?(?:make (?:an )?offer eligible|eligible for (?:make (?:an )?offer|offers?))\b'):
        if match['negative']:d.issue(match.group(),'Excluding offer eligibility is not supported by the current filter.')
        else:d.put('make_offer','true','Make an offer eligible.')
        d.take(match)
    for match in d.matches(r'\b(?P<negative>'+NEGATIVE+r'\s+)?wholesale(?: vehicles?)?(?: only)?\b'):
        if match['negative']:d.issue(match.group(),'Excluding wholesale is not supported by the current filter.')
        else:d.put('wholesale','true','Wholesale vehicles only.')
        d.take(match)
    cities={normalize(x['city']):x['city'] for x in d.reference.get('locations',[])}
    if cities:
        # City lists belong to the exclusion prefix until another field begins.
        options=choice_pattern(cities)
        pattern=r'\b(?:exclude|excluding|without|not in)\s+(?:cit(?:y|ies)\s+)?(?P<cities>(?:'+options+r')(?:\s*(?:,|and|or)\s*(?:'+options+r'))*)(?:\s+yards?)?\b'
        found=[]
        for match in d.matches(pattern):
            found.extend(cities[x.group()] for x in re.finditer(r'\b(?:'+options+r')\b',match['cities']));d.take(match)
        if found:d.put('exclude_city',pack(found),'Exclude all yards named '+', '.join(dict.fromkeys(found))+', across states.')


def dates_and_sort(d):
    for phrase,sort in {'closest first':'nearest','nearest first':'nearest','lowest mileage first':'odometer_asc','soonest auction first':'sale_date','newest first':'year_desc','lowest buy it now first':'price_asc'}.items():
        for m in d.matches(r'\b'+phrase+r'\b'):d.put('sort',sort,'Sort: '+phrase+'; sorting adds no vehicle restriction.');d.take(m)
    for phrase,sort in {'highest price first':'price_asc','highest buy it now first':'price_asc','oldest first':'year_desc','highest mileage first':'odometer_asc'}.items():
        for m in d.matches(r'\b'+phrase+r'\b'):
            d.put('sort',sort);d.put('reverse','true','Sort: '+phrase+'.');d.take(m)
    iso=r'(19\d{2}|20\d{2}) (\d{2}) (\d{2})'
    for m in d.matches(r'\b(?:sale|auction)s?\s+(?:between|from)\s+'+iso+r'\s+(?:and|to|through)\s+'+iso+r'\b'):
        d.put('sale_date_from','-'.join(m.groups()[:3]));d.put('sale_date_to','-'.join(m.groups()[3:]));d.take(m)
    today=d.clock.astimezone(ZoneInfo(TIMEZONE)).date()
    for m in d.matches(r'\b(?:auction|sale)(?:s)?\s+(today|tomorrow|this week|next week)\b'):
        term=m[1];start=today;end=today
        if term=='tomorrow':start=end=today+timedelta(days=1)
        if term=='this week':end=today+timedelta(days=6-today.weekday())
        if term=='next week':start=today+timedelta(days=7-today.weekday());end=start+timedelta(days=6)
        d.put('sale_date_from',start.isoformat());d.put('sale_date_to',end.isoformat(),f'Auction dates {start} through {end}, inclusive ({TIMEZONE}).');d.take(m)
    for m in d.matches(r'\b(?:sale|auction)\s+(?:on\s+)?(\d{4}) (\d{2}) (\d{2})\b'):
        value='-'.join(m.groups());d.put('sale_date_from',value);d.put('sale_date_to',value);d.take(m)
    for m in d.matches(r'\b(?:reverse (?:the )?order|reverse sort|descending order)\b'):d.put('reverse','true','Reverse the selected sort order.');d.take(m)
    for m in d.matches(r'\b(?:furthest|farthest) first\b'):d.put('sort','nearest');d.put('reverse','true','Sort by farthest yard first.');d.take(m)
    if d.filters.get('sort')=='nearest' and not d.filters.get('zip'):d.issue('closest first','Nearest sorting needs a US ZIP or a radius origin.')


def price_changes(d):
    pattern=r'\bbuy it now price\s+(dropped|decreased|reduced|reduction|increased|rose|changed|changes)(?:\s+(?:(?:by|of)\s+)?(?:at least\s+)?('+NUMBER+r')(?:\s*(percent|%))?)?'
    for match in d.matches(pattern):
        if match[1] not in ('dropped','decreased','reduced','reduction'):
            d.issue(match[0],'Price monitoring supports reductions only.');d.take(match);continue
        d.put('bin_price_changed','true')
        unit='percent' if match[3] or not match[2] else 'amount'
        d.put('bin_change_unit',unit)
        d.put('bin_change_min',format(amount(match[2]),'f') if match[2] else '0')
        window=re.compile(r'\s+(?:(?:in|over|during)\s+)?(?:the\s+)?(?:last|past|within)\s+(?:(\d+|a|one)\s+)?(minutes?|hours?|days?|weeks?)\b').match(d.remaining,match.end())
        if window:
            count='1' if not window[1] or window[1] in ('a','one') else window[1];period=window[2].rstrip('s')+'s'
            d.put('bin_change_recent','true');d.put('bin_change_count',count);d.put('bin_change_period',period,f'Price reduction observed within the last {count} {period}.');d.take(window)
        else:d.interpretations.append('Latest observed Buy It Now price reduction, without a time limit.')
        d.take(match)


def relative_windows(d):
    time=r'(?:in\s+)?(?:the\s+)?(?:last|past|within)\s+(?:(\d+|a|one)\s+)?(days?|weeks?|months?)'
    patterns=[(r'\b(?:newly added|recently added|added)\s+'+time.replace('days?|weeks?|months?','minutes?|hours?|days?|weeks?|months?')+r'\b','added'),
              (r'\bbuy it now\s+(?:added|became available)\s+'+time+r'\b','bin_added')]
    for pattern,prefix in sorted(patterns,key=lambda item:item[1]!='bin_added'):
        for match in d.matches(pattern):
            period=match[2].rstrip('s')+'s';count='1' if not match[1] or match[1] in ('a','one') else match[1]
            d.put('newly_added' if prefix=='added' else 'buy_now_recent','true')
            d.put(prefix+'_count',count);d.put(prefix+'_period',period,
                ('First seen by this app' if prefix=='added' else 'Buy It Now availability first observed')+' within '+count+' '+period+'. Unknown historical dates are excluded.')
            d.take(match)
    defaults=[(r'\bbuy it now\s+(?:added recently|recently added)\b','bin_added'),
              (r'\b(?:recent|recently added) buy it now\b','bin_added'),
              (r'\b(?:newly added|recently added)\b','added')]
    for pattern,prefix in defaults:
        for match in d.matches(pattern):
            d.put('newly_added' if prefix=='added' else 'buy_now_recent','true')
            d.put(prefix+'_count','1');d.put(prefix+'_period','days','Recent window defaults to 1 day.');d.take(match)



def parse_search(text,reference,*,now=None):
    """Return flat validated criteria plus interpretations and blocking issues.

    `reference`: makes, models [{make,model,aliases?}], locations [{city,state,zip}],
    yards. `now` must be timezone-aware. No data or original sentence is persisted.
    """
    if not isinstance(text,str) or not 1<=len(text.strip())<=MAX_TEXT or any(ord(c)<32 and c not in '\t\n\r' for c in text):
        raise ValueError(f'Describe a search using 1–{MAX_TEXT} characters without control characters.')
    clock=now or datetime.now(ZoneInfo(TIMEZONE))
    if clock.tzinfo is None:raise ValueError('Parser clock must include a timezone')
    d=Draft(text,reference,clock)
    # Recognize cross-field OR before specific rules consume its connective.
    for m in re.finditer(r'\bor\b',d.text):
        left,right=d.text[:m.start()],d.text[m.end():]
        lf={v for k,v in TYPES.items() if k in left};rf={v for k,v in TYPES.items() if k in right}
        if lf and rf and lf!=rf:d.issue('cross-field OR','This OR joins different price fields and cannot be represented. Split it into separate searches.')
    # Dates precede years so an ISO auction date is never a model year.
    dates_and_sort(d);price_changes(d);relative_windows(d);explicit_source_fields(d)
    take_choices(d,'sale_status',source_aliases(d,'sale_status'))
    key_status(d);identities(d);amounts(d);years(d);locations(d);categories(d)
    if d.filters.get('sort')=='nearest' and d.filters.get('zip'):
        d.unresolved=[x for x in d.unresolved if x['phrase']!='closest first']
    # OR is safe only inside one field. All other leftover OR expressions block.
    if re.search(r'\bor\b',d.remaining) :
        # Remaining OR is expected between same-field categories/makes/models.
        clauses=re.split(r'\bor\b',d.text)
        fields=[]
        for clause in clauses:
            found=set()
            for field,aliases in CATEGORIES.items():
                if any(re.search(r'\b'+re.escape(a)+r'\b',clause) for a in aliases):found.add(field)
            for field in ('color','sale_status','body_style','drive','document_type','currency','title_state'):
                if any(re.search(r'\b'+re.escape(a)+r'\b',clause) for a in source_aliases(d,field)):found.add(field)
            if any(re.search(r'\b'+re.escape(normalize(x))+r'\b',clause) for x in reference.get('makes',[])):found.add('make')
            if any(re.search(r'\b'+re.escape(normalize(x['model']))+r'\b',clause) for x in reference.get('models',[])):found.add('model')
            if re.search(r'\b(?:keys?|has keys|no keys)\b',clause):found.add('keys')
            if re.search(r'\b(?:within|zip)\b',clause):found.add('location')
            if re.search(r'\bdocument state\b',clause):found.add('title_state')
            fields.append(found)
        fields=[field for field in fields if field]
        for left,right in zip(fields,fields[1:]):
            if left and right and (not left&right or left-right and right-left):
                d.issue('OR','These alternatives belong to different fields. Split them into separate searches.')
    fillers=r'\b(?:find|me|show|looking|look|for|i|want|a|an|the|that|have|has|with|and|or|in|of|only|vehicles|vehicle|please|some|to|zip|code|yard|yards|available)\b'
    residual=re.sub(fillers,' ',d.remaining)
    residual=re.sub(r'[\s,.;:!?]+',' ',residual).strip()
    if residual:
        from difflib import get_close_matches
        from vehicle_names import name_key
        candidates={name_key(value):value for value in [*reference.get('makes',[]),*(item['model'] for item in reference.get('models',[]))]}
        suggestions=[]
        tokens=residual.split()
        for width in (3,2,1):
            for offset in range(len(tokens)-width+1):
                key=name_key(' '.join(tokens[offset:offset+width]))
                if len(key)<4 or key in candidates:continue
                for found in get_close_matches(key,list(candidates),n=3,cutoff=.8):suggestions.append(candidates[found])
        d.issue(residual,'Not understood. Edit the draft or describe this restriction using supported filters.',list(dict.fromkeys(suggestions))[:5])
    for field,excluded in EXCLUSION_FIELDS.items():
        if field in d.filters and excluded in d.filters:
            from inventory import choices
            if set(choices(d.filters[field]))&set(choices(d.filters[excluded])):
                d.conflicts.append('The same '+field.replace('_',' ')+' value is both required and excluded.')
    from inventory import saved_criteria
    try:filters=saved_criteria(d.filters)
    except ValueError as exc:filters={};d.conflicts.append(str(exc))
    if not d.filters and not d.unresolved:d.issue(text,'No supported search criteria found.')
    return {'filters':filters,'interpretations':list(dict.fromkeys(d.interpretations)),
            'unresolved':d.unresolved,'conflicts':list(dict.fromkeys(d.conflicts)),
            'ready':not d.unresolved and not d.conflicts}
