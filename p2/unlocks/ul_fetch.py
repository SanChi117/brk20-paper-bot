import json, time, urllib.request, os, gzip
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=120).read()
        except Exception as e:
            print('ERR', u, e, flush=True); time.sleep(3)
os.makedirs('out', exist_ok=True)
lst = get('https://defillama-datasets.llama.fi/emissionsProtocolsList')
open('out/list.json.gz', 'wb').write(gzip.compress(lst or b'null'))
L = json.loads(lst or b'[]'); print('list', type(L), len(L) if L else 0, str(L[:1])[:600] if isinstance(L, list) else str(L)[:600], flush=True)
ids = []
for x in (L if isinstance(L, list) else []):
    i = x
    if i: ids.append(x)
det = {}
for n, x in enumerate(ids):
    key = x.get('token') if isinstance(x, dict) else x
    name = x.get('protocolId') or x.get('name') if isinstance(x, dict) else x
    for u in (f'https://defillama-datasets.llama.fi/emissions/{key}', f'https://defillama-datasets.llama.fi/emissions/{name}'):
        b = get(u)
        if b and len(b) > 50:
            det[str(key)] = json.loads(b); break
    if n < 2: print('sample', str(det.get(str(key)))[:1500], flush=True)
    time.sleep(0.2)
open('out/detail.json.gz', 'wb').write(gzip.compress(json.dumps(det).encode()))
print('details', len(det), flush=True)
