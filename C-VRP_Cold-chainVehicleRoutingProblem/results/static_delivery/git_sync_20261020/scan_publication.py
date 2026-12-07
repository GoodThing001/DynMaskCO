import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[4]
WORK = Path(__file__).parent
plan = json.loads((WORK/'publish_plan.json').read_text(encoding='utf-8'))
secrets = set()

def collect(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if any(k in key.lower() for k in ['password', 'passphrase', 'token', 'api_key', 'secret']) and isinstance(item, str) and len(item) >= 8:
                secrets.add(item.encode('utf-8'))
            elif isinstance(item, (dict,list)):
                collect(item)
    elif isinstance(value, list):
        for item in value:
            collect(item)

for name in ['.vscode/sftp.json', '.vscode/sftp.3080.json']:
    p = ROOT/name
    if p.exists():
        collect(json.loads(p.read_text(encoding='utf-8-sig')))

patterns = {
    'github_token': rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})',
    'aws_access_key': rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'private_key': rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',
    'credential_url': rb'https?://[^\s/:]{3,}:[^\s/@]{8,}@',
}
findings = []
members = 0

def scan(name, data, generic):
    if any(s in data for s in secrets):
        findings.append({'file': name, 'kind': 'local_connection_secret'})
    if generic:
        for kind, pattern in patterns.items():
            if re.search(pattern, data):
                findings.append({'file': name, 'kind': kind})

for name, info in plan['add_or_update'].items():
    data = (ROOT/name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == info['sha256'], name
    generic = '/comparisons/static_coldchain/upstream/' not in name
    scan(name, data, generic)
    if name.endswith('.zip'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for member in z.infolist():
                if not member.is_dir():
                    scan(name+'::'+member.filename, z.read(member), True)
                    members += 1
result = {'status': 'PASS' if not findings else 'FAIL', 'files_scanned':len(plan['add_or_update']), 'zip_members_scanned': members, 'known_local_credentials_checked_without_disclosure':True, 'source_files_still_match_plan':True, 'findings':findings}
(WORK/'secret_scan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
assert not findings, 'Publication blocked: resolve findings; no matched secret content is printed.'
