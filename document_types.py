"""Copart title-code wording reviewed per code AND issuing jurisdiction.

The export has no full description. Do not infer a jurisdiction from yard country
or extend a listing's wording to the same code in another jurisdiction.
"""
# code, issuing state, source wording, representative Copart listing
REVIEWED=[
 ('SC','OR','Salvage Title Certificate','https://www.copart.com/lot/64142066/salvage-2020-ram-2500-laramie-ca-vallejo'),
 ('SC','CA','Salvage Certificate','https://www.copart.com/lot/42009886/salvage-2023-land-rover-range-rover-se-ca-vallejo'),
 ('SC','IL','Salvage Certificate','https://www.copart.com/lot/73304476/salvage-2026-land-rover-discovery-s-ca-sacramento'),
 ('SC','NC','Salvage Certificate Of Title','https://www.copart.com/lot/63578206/salvage-2025-ford-f150-raptor-tx-houston'),
 ('CT','OR','Certificate Of Title','https://www.copart.com/lot/54323006/clean-title-1977-chevrolet-1500-pu-ext-c-12t-4-or-portland-north'),
 ('CT','TX','Certificate Of Title','https://www.copart.com/pl/lot/69376086/clean-title-2013-dodge-charger-se-ca-bakersfield'),
 ('LS','OR','Lien Papers Salvage','https://www.copart.com/lot/58450776/salvage-2016-ford-flex-se-or-eugene'),
 ('LU','OR','Lien Papers, Clean Title','https://www.copart.com/lot/65961306/clean-title-1999-dodge-ram-2500-or-eugene'),
 ('PX','OR','Non Public Clean Title','https://www.copart.com/lot/73508356/clean-title-2019-nissan-sentra-sv-or-portland-north'),
 ('DV','OR','Dis/dlr/exp Only Clean Title','https://www.copart.com/lot/54001406/clean-title-2009-dodge-journey-sxt-ca-sacramento'),
 ('SD','OR','Dis/dlr/exp Only Salvage Title','https://www.copart.com/lot/69340456/salvage-2025-tesla-model-x-ca-los-angeles'),
 ('CZ','OR','Dealer Only Clean Title','https://www.copart.com/lot/67642426/clean-title-2022-land-rover-defender-110-or-portland-north'),
 ('ST','OR','Salvage Title','https://www.copart.com/lot/70131696/salvage-2019-kia-forte-lxs-or-portland-north'),
 ('RB','FL','Cert Of Title Slvg Rebuildable','https://www.copart.com/lot/74968126/salvage-2020-bentley-continental-gt-ca-sacramento'),
 ('SM','NY','Mv-907a Salvage Certificate','https://www.copart.com/lot/53644336/salvage-2022-bmw-x5-m-ca-los-angeles'),
 ('NU','ON','Permit No Brand - Unfit','https://www.copart.com/lot/62416306/clean-title-2008-lexus-rx-400h-pa-pittsburgh-north'),
 ('ST','ON','Permit Salvage','https://www.copart.com/lot/61819746/salvage-2012-nissan-altima-2-5-ny-rochester'),
 ('BV','AB','Bos - Salvage','https://www.copart.com/lot/50996626/salvage-2016-mazda-cx-3-sport-ab-calgary'),
]
BY_PAIR={(code,state):(name,url) for code,state,name,url in REVIEWED}
LABELS={name.upper():name for _,_,name,_ in REVIEWED}

def document_type(code,state):
    if not code:return None
    found=BY_PAIR.get((code,state))
    return found[0].upper() if found else f'UNVERIFIED DOCUMENT ({code} - {state or "UNSPECIFIED"})'

def document_label(value):
    return LABELS.get(value,value.replace('UNVERIFIED DOCUMENT','Unverified document').replace('UNSPECIFIED','unspecified'))

def document_state_label(code):
    from locations import state_label,US,CANADA
    if code in US or code in CANADA:return state_label(code)
    return f'{code} - Unverified jurisdiction'
