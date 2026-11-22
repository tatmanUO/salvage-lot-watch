"""Build factual fee bands from Copart's public CMS table snapshots (no credentials)."""
from decimal import Decimal
import hashlib,html,json,re
from pathlib import Path

def tables(document):
    result=[]
    for table in re.findall(r'<table\b.*?</table>',document,re.S):
        rows=[]
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',table,re.S):
            cells=[' '.join(html.unescape(re.sub('<[^>]+>',' ',cell)).split()) for cell in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',row,re.S)]
            if len(cells)!=2 or not cells[0].startswith('$'):continue
            values=re.findall(r'\d[\d,]*(?:\.\d+)?',cells[0]);low=int(Decimal(values[0].replace(',',''))*100);high=int(Decimal(values[1].replace(',',''))*100) if len(values)>1 else None
            amount=cells[1]
            rows.append(dict(min_cents=low,max_cents=high,rate=str(Decimal(amount.rstrip('%'))/100) if '%' in amount else None,flat_cents=0 if amount=='FREE' else None if '%' in amount else int(Decimal(amount.replace('$','').replace(',',''))*100)))
        for left,right in zip(rows,rows[1:]):
            if left['max_cents']==right['min_cents']:left['max_cents']-=1
            if left['max_cents']+1!=right['min_cents']:raise ValueError('Non-contiguous fee table')
        if not rows or rows[0]['min_cents']!=0 or rows[-1]['max_cents'] is not None:raise ValueError('Incomplete fee table')
        result.append(rows)
    if len(result)!=12:raise ValueError('Expected all 12 published tables')
    return result

if __name__=='__main__':
    schedules={};sources=[]
    for buyer,slug in [('public','non-licensed'),('licensed_standard','licensed-less'),('licensed_preferred','licensed-more')]:
        path=Path('/tmp/copart-cms-'+slug+'.html');raw=path.read_text();parsed=tables(raw)
        for title,base in [('clean',0),('non_clean',6)]:
            for vehicle,offset in [('standard',0),('heavy',2)]:
                for payment,index in [('secure',0),('non_secure',1)]:schedules[':'.join([buyer,title,vehicle,payment])]=parsed[base+offset+index]
            for bid,index in [('prebid',4),('live',5)]:schedules[':'.join([buyer,title,bid])]=parsed[base+index]
        sources.append(dict(buyer=buyer,url='https://www.copart.com/content/us/en/member-fees-us-'+slug,cms_url='https://www.copart.com/CMS/en/Content/US/EN/member-fees-us-'+slug,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    Path('data/copart-fees-us.json').write_text(json.dumps(dict(verified_at='2026-11-14',currency='USD',sources=sources,gate_cents=dict(clean=7900,non_clean=9500),environmental_cents=1500,title_cents=dict(usps=1500,fedex=2000,pickup=2000,none=0),schedules=schedules),indent=2)+'\n')
    print('Verified',len(schedules),'fee schedules')
