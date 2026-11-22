"""Apply reviewed code/state category mappings to existing lots without reimport.
Source document codes, raw details, snapshot provenance and saved searches stay
unchanged. Future CSV imports derive these categories automatically.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect
from locations import TITLE_PAIRS
if __name__=='__main__':
 client,lots=connect();changed=0
 for (code,state),group in TITLE_PAIRS.items():
  changed+=lots.update_many({'title_type':code,'title_state':state,'title_group':{'$ne':group}},{'$set':{'title_group':group}}).modified_count
 print({'lots_recategorized':changed,'lots_total':lots.count_documents({})})
 client.close()
