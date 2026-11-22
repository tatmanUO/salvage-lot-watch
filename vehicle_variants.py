"""Reviewed identities spanning inconsistent source model groups/details/trim.

Only fixed server-owned predicates are used. Adding aliases never adds arbitrary
regular expressions from user input. Snapshot inspection documented in README.
"""
VARIANTS = {
 'SUBARU_WRX': ('Subaru WRX (all trims)', {'make':'SUBARU', '$or':[
     {'model_group':'WRX'}, {'model':{'$regex':r'\bWRX\b'}},
     {'details.Vehicle.Trim':{'$regex':r'\bWRX\b'}}]}),
 'SUBARU_WRX_STI': ('Subaru WRX STI', {'make':'SUBARU', 'details.Vehicle.Trim':{'$regex':r'\bSTI\b'},
     '$or':[{'model_group':'WRX'}, {'model':{'$regex':r'\bWRX\b'}},
            {'details.Vehicle.Trim':{'$regex':r'\bWRX\b'}}]}),
 'FORD_F150_LIGHTNING': ('Ford F-150 Lightning (electric)', {'make':'FORD', '$or':[
     {'model_group':'F150 LIGHT'}, {'model':'F150', 'details.Vehicle.Trim':{'$regex':r'^LIGHTNING\b'}}]}),
}
ALIASES = {
 'SUBARU_WRX': ['subaru impreza wrx','impreza wrx','imprza wrx','subaru wrx','wrx'],
 'SUBARU_WRX_STI': ['subaru impreza wrx sti','impreza wrx sti','subaru wrx sti','wrx sti'],
 'FORD_F150_LIGHTNING':['ford f150 lightning','ford f 150 lightning','f 150 lightning','f150 lightning'],
}
