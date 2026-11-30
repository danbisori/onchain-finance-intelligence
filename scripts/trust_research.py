import os,json,pathlib,urllib.request,datetime
root=pathlib.Path(__file__).resolve().parents[1]
key=os.getenv('OPENAI_API_KEY','').strip()
model=os.getenv('OFI_AI_MODEL','').strip()
if os.getenv('OFI_TRUST_ENABLED')!='true' or not key or not model: raise SystemExit('Not enabled: explicit opt-in, key and web-search-compatible model required')
project=os.getenv('PROJECT_NAME','').strip()
if not project or len(project)>120: raise SystemExit('Project name required, max 120 characters')
data={k:os.getenv(k,'')[:300] for k in ('PROJECT_NAME','SYMBOL','CHAIN','WEBSITE')}
data['date']=datetime.date.today().isoformat()
prompt=(root/'scripts/trust_prompt.txt').read_text(encoding='utf-8')
payload={'model':model,'instructions':prompt,'input':json.dumps(data,ensure_ascii=False),'tools':[{'type':'web_search'}],'tool_choice':'required','include':['web_search_call.action.sources'],'max_output_tokens':14000,'store':False}
req=urllib.request.Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
try:
    with urllib.request.urlopen(req,timeout=250) as res:r=json.load(res)
    calls=[x for x in r.get('output',[]) if x.get('type')=='web_search_call' and x.get('status')=='completed']
    if not calls:raise ValueError('no completed web search')
    s='\n'.join(c.get('text','') for x in r.get('output',[]) if x.get('type')=='message' for c in x.get('content',[]) if c.get('type')=='output_text')
    s=s.strip()
    if s.startswith('```'):s=s.split('\n',1)[1].rsplit('```',1)[0].strip()
    d=json.loads(s)
    expected={f'{i}-{j}' for i in range(1,9) for j in range(1,5)}
    items=d.get('items',[]);hf=d.get('hardFails',[])
    if d.get('schema')!='KJS-CRYPTO-MICROSCOPE-v0.1' or len(items)!=32 or {x.get('id') for x in items}!=expected or len(hf)!=5 or {x.get('id') for x in hf}!={f'HF{i}' for i in range(1,6)}:raise ValueError('incomplete schema')
    if any(x.get('score') not in (0,2,3,5) or x.get('status') not in ('met','partial','failed','unverified') for x in items):raise ValueError('invalid scoring')
    if any(x.get('state') not in ('yes','no','unknown') for x in hf):raise ValueError('invalid hard fail')
    d['reviewed']=False
    out=root/'trust_output';out.mkdir(exist_ok=True)
    (out/'evaluation-draft.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    sources=[x.get('action',{}).get('sources',[]) for x in calls]
    (out/'search-sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Unreviewed draft generated; source and identity validation required. No publishing.')
except Exception:
    print('Web research or JSON validation failed; no evaluation published.');raise SystemExit(1)
