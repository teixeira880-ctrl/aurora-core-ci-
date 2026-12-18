"""Offline FR catalogue ranking experiment; never executes tools."""
import hashlib, json, re, time, unicodedata
from pathlib import Path
import httpx
import numpy as np
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parent.parent
paths = list((ROOT / 'knowledge').rglob('TOOL_SCHEMAS_134.json'))
if len(paths) != 1:
    raise SystemExit('Expected exactly one TOOL_SCHEMAS_134.json in knowledge.')
raw = paths[0].read_bytes()
all_tools = json.loads(raw.decode('utf-8-sig'))['tools']
tools = [t for t in all_tools if t.get('exposed_to_profiles')]
assert len(all_tools) == 134 and len(tools) == 120
names = [t['name'] for t in tools]
assert len(set(names)) == len(names)
texts = [t['name'].replace('_', ' ') + ' ' + t['description'] for t in tools]

def tokens(s):
    return re.findall(r'\w+', ''.join(c for c in unicodedata.normalize('NFKD', s.lower()) if not unicodedata.combining(c)))

with httpx.Client(base_url='http://127.0.0.1:11434', timeout=180, trust_env=False) as client:
    tags = client.get('/api/tags'); tags.raise_for_status()
    model = next(m for m in tags.json()['models'] if m['name'] in ('bge-m3', 'bge-m3:latest'))
    digest = hashlib.sha256(raw + model['digest'].encode() + b'v2-description-only').hexdigest()
    cache = ROOT / 'tools' / ('selector-' + digest[:20] + '.npy')
    def embed(items):
        r = client.post('/api/embed', json={'model':'bge-m3','input':items,'truncate':False}); r.raise_for_status()
        a = np.asarray(r.json()['embeddings'], dtype=np.float32)
        if a.shape != (len(items), 1024) or not np.isfinite(a).all(): raise ValueError('Invalid embedding')
        return a / np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
    if cache.exists():
        vectors = np.load(cache, allow_pickle=False)
        if vectors.shape != (120,1024) or not np.isfinite(vectors).all(): raise ValueError('Invalid cache; delete '+str(cache))
        print('Index loaded from disk.')
    else:
        print('Indexing 120 tools...')
        batches=[]
        for i in range(0,len(texts),8):
            batches.append(embed(texts[i:i+8])); print(f'{min(i+8,len(texts))}/120',flush=True)
        vectors=np.concatenate(batches); np.save(cache,vectors,allow_pickle=False)
    bm=BM25Okapi([tokens(t) for t in texts])
    def rank(question):
        start=time.perf_counter()
        sem=vectors @ embed([question])[0]
        lex=bm.get_scores(tokens(question))
        # Reciprocal rank fusion; lexical ties share ranks, no lexical vote for zero matches.
        sr=np.array([1+np.count_nonzero(sem>s) for s in sem])
        lr=np.array([1+np.count_nonzero(lex>s) for s in lex])
        combined=1/(60+sr)+np.where(lex>0,1/(60+lr),0)
        return np.argsort(-combined,kind='stable'), time.perf_counter()-start
    print('\nAURORA SELECTOR V2 | FR catalogue | ranking only | sair to exit')
    while True:
        try: q=input('\nPedido: ').strip()
        except (EOFError,KeyboardInterrupt): break
        if q.lower()=='sair': break
        if not q: continue
        order, elapsed=rank(q)
        for j,i in enumerate(order[:10],1): print(f'{j:2}. {names[i]}')
        print(f'Tempo: {elapsed:.3f} s | No tools executed.')
