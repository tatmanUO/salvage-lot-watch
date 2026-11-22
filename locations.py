"""Display labels only; filter criteria retain source codes."""
US = dict(pair.split(':',1) for pair in ('AL:Alabama|AK:Alaska|AZ:Arizona|AR:Arkansas|CA:California|CO:Colorado|CT:Connecticut|DE:Delaware|DC:District of Columbia|FL:Florida|GA:Georgia|HI:Hawaii|ID:Idaho|IL:Illinois|IN:Indiana|IA:Iowa|KS:Kansas|KY:Kentucky|LA:Louisiana|ME:Maine|MD:Maryland|MA:Massachusetts|MI:Michigan|MN:Minnesota|MS:Mississippi|MO:Missouri|MT:Montana|NE:Nebraska|NV:Nevada|NH:New Hampshire|NJ:New Jersey|NM:New Mexico|NY:New York|NC:North Carolina|ND:North Dakota|OH:Ohio|OK:Oklahoma|OR:Oregon|PA:Pennsylvania|RI:Rhode Island|SC:South Carolina|SD:South Dakota|TN:Tennessee|TX:Texas|UT:Utah|VT:Vermont|VA:Virginia|WA:Washington|WV:West Virginia|WI:Wisconsin|WY:Wyoming|PR:Puerto Rico|VI:US Virgin Islands|GU:Guam|AS:American Samoa|MP:Northern Mariana Islands').split('|'))
CANADA=dict(pair.split(':',1) for pair in ('AB:Alberta|BC:British Columbia|MB:Manitoba|NB:New Brunswick|NL:Newfoundland and Labrador|NS:Nova Scotia|NT:Northwest Territories|NU:Nunavut|ON:Ontario|PE:Prince Edward Island|QC:Quebec|SK:Saskatchewan|YT:Yukon').split('|'))
COUNTRIES={'USA':'United States','US':'United States','CAN':'Canada','CA':'Canada','GBR':'United Kingdom','GB':'United Kingdom','MEX':'Mexico'}
def state_label(code,country=None):
    country=(country or '').upper()
    if country in ('CAN','CA','CANADA') or not country and code in CANADA:return f'{code} - {CANADA.get(code,code)} - Canada'
    if country in ('USA','US','UNITED STATES','') and code in US:return f'{code} - {US[code]}'
    return f'{code} - {COUNTRIES.get(country,country.title())}' if country else code

# Category names are checked against the snapshot's makes/models/body styles
# and Copart's public vehicle categories. Unclear rare codes stay unclassified.
VEHICLE_TYPES={
 'V':'Automobiles (cars, SUVs and pickups)', 'A':'ATVs and side-by-sides',
 'B':'Buses','C':'Motorcycles','D':'Dirt bikes','E':'Industrial equipment',
 'F':'Agriculture and farm equipment','J':'Jet skis','K':'Medium-duty / box trucks',
 'L':'Trailers','M':'Boats','N':'Construction equipment','R':'RVs and campers',
 'S':'Snowmobiles','U':'Heavy-duty trucks','H':'Other / unclassified (H)',
 'I':'Other / unclassified (I)'}

def vehicle_type_label(code):return VEHICLE_TYPES.get(code,'Other / unclassified ('+str(code)+')')

# Title groups are deliberately conservative. Some document codes have different
# meanings by issuing state (e.g. CD); unknown combinations are never called clean.
TITLE_GROUPS={'CLEAN TITLE':'Clean title','SALVAGE TITLE':'Salvage title','NON-REPAIRABLE':'Non-repairable','OTHER / UNCLASSIFIED':'Other / unclassified documents'}
TITLE_DOCUMENTS={'CT':'Certificate of title','SC':'Salvage certificate','ST':'Salvage title','SV':'Salvage vehicle title','BS':'Bill of sale'}
TITLE_PAIRS={
 ('CZ','SC'):'CLEAN TITLE',
 **{pair:'SALVAGE TITLE' for pair in [('RB','FL'),('RS','KY'),('S1','MD'),('SM','NY'),('FS','MA'),('RH','FL'),('SD','MO'),('SQ','SC')]},
 **{pair:'NON-REPAIRABLE' for pair in [('CD','FL'),('BP','IN'),('BP','HI'),('BS','KY'),('NR','CA'),('NR','NS'),('NT','DE'),('NX','TX'),('PO','MI'),('PO','NY'),('DN','CA'),('B1','GA')]}}

from title_evidence import EVIDENCE
TITLE_PAIRS.update({(code,state):group for code,state,group,_ in EVIDENCE})

def title_group(code,state):
    if (code,state) in TITLE_PAIRS:return TITLE_PAIRS[(code,state)]
    if code=='CT':return 'CLEAN TITLE'
    if code in ('SC','ST','SV'):return 'SALVAGE TITLE'
    return 'OTHER / UNCLASSIFIED'

def title_label(code,state):
    group=TITLE_GROUPS[title_group(code,state)]
    suffix=' - '.join(v for v in (code,state) if v)
    return f'{group} ({suffix})' if suffix else group

CONDITIONS={
 'D':'Run & Drive Verified (D)',
 'S':'Engine starts (S)',
 'E':'Enhanced vehicle (E)',
 'N':'Not specified / unverified (N)',
}
def condition_label(code):return CONDITIONS.get(code,f'Unverified condition ({code})') if code else 'Not specified'
def run_label(value):return 'NONE' if value=='DEFAULT' else value


def document_labels(pairs):
    """Explain observed code/state combinations without promoting guesses."""
    by_code={}
    for code,state in pairs:
        if not code:continue
        by_code.setdefault(code,{}).setdefault(title_group(code,state),set()).add(state or '?')
    labels={}
    for code,groups in by_code.items():
        parts=[]
        if code in TITLE_DOCUMENTS:parts.append(TITLE_DOCUMENTS[code])
        for group,states in sorted(groups.items()):
            label='Unverified' if group=='OTHER / UNCLASSIFIED' else TITLE_GROUPS[group]
            parts.append(label+' — '+', '.join(sorted(states)))
        labels[code]='; '.join(parts)
    return labels
