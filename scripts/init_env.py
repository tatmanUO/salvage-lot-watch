"""Create missing deployment secrets locally; never print their values."""
import base64
import os
from pathlib import Path
import secrets
p=Path('.env')
content=p.read_text() if p.exists() else ''
keys={line.split('=',1)[0] for line in content.splitlines() if '=' in line}
entries={'SESSION_SECRET':secrets.token_urlsafe(48),'FEED_ENCRYPTION_KEY':base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}
with p.open('a') as f:
    if content and not content.endswith('\n'): f.write('\n')
    for key,value in entries.items():
        if key not in keys: f.write(key+'='+value+'\n')
os.chmod(p,0o600)
print('Deployment secret file ready; existing values preserved.')
