"""Summarize every raw document code; no VINs, account info or credentials.
Usage: python scripts/title_document_report.py copart/salesdata.csv
"""
import csv,collections,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from locations import TITLE_DOCUMENTS,title_group,TITLE_GROUPS
from title_evidence import EVIDENCE

def report(path):
 counts=collections.Counter();states=collections.defaultdict(collections.Counter)
 for row in csv.DictReader(open(path,encoding='utf-8-sig')):
  code=row.get('Sale Title Type','').strip() or '(missing)';state=row.get('Sale Title State','').strip() or '(missing)'
  counts[code]+=1;states[code][state]+=1
 metadata=Path(str(path)+'.metadata.json')
 stamp=json.loads(metadata.read_text()).get('downloaded_at','unknown') if metadata.exists() else 'unknown'
 text=['# Sale document audit','',
 f'Snapshot downloaded: {stamp}. Counts describe the local export, including two malformed rows rejected by the importer. This summary contains no VINs or raw vehicle exports.', '',
 'The CSV has **Sale Title Type** and **Sale Title State**, but no full document description. A code is not a state abbreviation. Its meaning/category can depend on the issuing state, which can differ from the yard state. Not every unknown code is salvage. An official broad category does not establish road-registration or export eligibility. Confirm the actual source document before buying.', '',
 'Every code is listed below with its issuing-state distribution. Verified categories are applied only to reviewed code/state pairs. Remaining pairs are explicitly unverified; geography or damage alone is insufficient to decode them.', '',
 '| Code | Rows | Issuing states (count) | Verified category by state / uncertainty |',
 '| --- | ---: | --- | --- |']
 for code,count in counts.most_common():
  findings=[]
  groups=collections.defaultdict(list)
  for state in sorted(states[code]):groups[title_group(code,state)].append(state)
  for group,items in groups.items():findings.append(('Unverified' if group=='OTHER / UNCLASSIFIED' else TITLE_GROUPS[group])+': '+', '.join(items))
  text.append('| '+code+' | '+str(count)+' | '+', '.join(f'{state} ({n})' for state,n in states[code].most_common())+' | '+'; '.join(findings)+' |')
 text+=['','## Newly reviewed source evidence','', '| Code | Issuing state | Copart category | Source |','| --- | --- | --- | --- |']
 for code,state,group,url in EVIDENCE:text.append(f'| {code} | {state} | {TITLE_GROUPS[group]} | [Copart]({url}) |')
 text+=['', 'Example full wording: RB/FL is “Cert Of Title Slvg Rebuildable” on [this Copart listing](https://www.copart.com/lot/74968126/salvage-2020-bentley-continental-gt-ca-sacramento). DV/TN is “Dis/dlr/exp Only Clean Title” on [this listing](https://www.copart.com/lot/46861176/clean-title-2025-horizon-dump-trailer-ca-vallejo). These are specific combinations, not universal translations for RB or DV.', '',
 'The app’s sale-document menu now shows categories with the states where they were verified and lists unverified states separately. Selecting a raw code still searches all issuing states. Use Vehicle title type for a broad category; the detail page retains the exact code and issuing state. The code summary does not imply a legal title interpretation.', '',
 '## Condition codes','',
 '| Code | Snapshot observations | Display |','| --- | --- | --- |',
 '| D | 88,282; all Runs/Drives = Run & Drive Verified | Run & Drive Verified |',
 '| S | 10,091; all Runs/Drives = Vehicle Starts | Engine starts |',
 '| E | 37,986; all Runs/Drives = DEFAULT | Enhanced vehicle; not a running guarantee |',
 '| N | 13; Runs/Drives missing | Not specified / unverified |','',
 'E was cross-checked against [lot 46861176](https://www.copart.com/lot/46861176/clean-title-2025-horizon-dump-trailer-ca-vallejo), marked Enhanced Vehicles by Copart. [Copart definitions](https://www.copart.com/CMS/en/Content/us/en/_loticons/lot-icon-list.html) describe Run & Drive, Engine Start and Enhanced Vehicles. Enhanced is an enhancement-service/program designation, not a mechanical inspection grade. N is not safe to label “non-runner”: one of the snapshot’s N lots is shown as Run and Drive on a later public listing. No authoritative N code definition was found.', '',
 'Raw DEFAULT run status displays as NONE. Missing/unknown operational status is never interpreted as “does not run.”','']
 return '\n'.join(text)
if __name__=='__main__':
 Path('docs/title-documents.md').write_text(report(sys.argv[1]))
 print('Wrote docs/title-documents.md')
