"""Build a private preview from the original Ranking Worker. Never deploys."""
import argparse, json
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--ranking-worker',required=True,type=Path)
p.add_argument('--index',default=Path('index.html'),type=Path)
p.add_argument('--output',required=True,type=Path)
args=p.parse_args()
original=args.ranking_worker.read_text()
bridge=Path(__file__).with_name('catalog-bridge.mjs').read_text()
bridge=bridge.replace('export { validateEstrFeed, mergeEstrenesFeed, ESTR_FEED };','')
index=args.index.read_text()
assert '</body>' in index
index=index.replace('</body>','<a href="/" style="position:fixed;bottom:1rem;right:1rem;background:#1e293b;color:white;padding:.65rem 1rem;border-radius:.5rem;z-index:100">Volver a Ranking</a></body>')
extra=bridge+'\nconst ESTR_PAGE='+json.dumps(index,ensure_ascii=False)+';\n'+r"""
let estrCached=null, estrCachedTime=0, estrPending=null;
async function getEstrFeed(){
 if(estrCached&&Date.now()-estrCachedTime<300000)return estrCached;
 if(estrPending)return estrPending;
 estrPending=(async()=>{
  try{
   const r=await fetch(ESTR_FEED,{signal:AbortSignal.timeout(6000),redirect:'error'});
   if(!r.ok)throw Error('Feed unavailable');
   const text=await r.text();if(text.length>5000000)throw Error('Feed too large');
   const feed=JSON.parse(text);validateEstrFeed(feed);
   estrCached=feed;estrCachedTime=Date.now();return feed;
  }catch{return estrCached;}
  finally{estrPending=null;}
 })();
 return estrPending;
}
async function loadCombinedTitles(env){
 const original=await loadTitles(env);
 const feed=await getEstrFeed();
 if(!feed)return {...original,estrenesStatus:'unavailable'};
 try{const joined=mergeEstrenesFeed(original.titles,feed);
 return {...original,titles:joined.titles.filter(isVisible),estrenesStatus:'connected',estrenesReport:joined.report};
 }catch{return {...original,estrenesStatus:'unavailable'};}
}
function estrLink(html){
 return html.replace('</header>','<a href="/estrenes/" style="display:inline-block;padding:.65rem 1rem;margin:.5rem;border:1px solid currentColor;border-radius:.5rem;text-decoration:none">Estrenes semanales · IMDb / RT / Metacritic</a></header>');
}
"""
def exactly(old,new):
 global original
 if original.count(old)!=1: raise ValueError(f'Original changed, expected exactly one matching line: {old[:90]}')
 original=original.replace(old,new,1)
exactly("const PUBLIC_KEYS=['id'","const PUBLIC_KEYS=['estrenes','id'")
exactly("async function setPreference(env,{id,patch}){const current=await loadTitles(env);","async function setPreference(env,{id,patch}){const current=await loadCombinedTitles(env);")
exactly("  if(path==='/'&&(req.method==='GET'||req.method==='HEAD'))return new Response(req.method==='HEAD'?null:await withKnownPosters(listPage(compactPage(appearancePage(rankingPage(mobilePage(PUBLIC_PAGE)))))),{headers:PAGE_HEADERS});",
"""   if(path==='/estrenes'&&req.method==='GET')return Response.redirect(new URL('/estrenes/',req.url),302);
   if(path==='/estrenes/'&&(req.method==='GET'||req.method==='HEAD'))return new Response(req.method==='HEAD'?null:ESTR_PAGE,{headers:PAGE_HEADERS});
   if(path==='/estrenes/data/estrenos.json'&&req.method==='GET'){const feed=await getEstrFeed();return feed?json(feed):json({error:'Catálogo semanal no disponible'},503);}
   if(path==='/'&&(req.method==='GET'||req.method==='HEAD'))return new Response(req.method==='HEAD'?null:estrLink(await withKnownPosters(listPage(compactPage(appearancePage(rankingPage(mobilePage(PUBLIC_PAGE))))))),{headers:PAGE_HEADERS});""")
exactly("if(path==='/api/catalog'&&req.method==='GET'){const {titles}=await loadTitles(env);return json({titles:titles.map(publicTitle),lastSync:await lastSync(env)})}","if(path==='/api/catalog'&&req.method==='GET'){const {titles,estrenesStatus,estrenesReport}=await loadCombinedTitles(env);return json({titles:titles.map(publicTitle),lastSync:await lastSync(env),estrenesStatus,estrenesReport})}")
exactly("if(path==='/api/admin/catalog'&&req.method==='GET')return json(await loadTitles(env));","if(path==='/api/admin/catalog'&&req.method==='GET')return json(await loadCombinedTitles(env));")
args.output.parent.mkdir(exist_ok=True,parents=True)
args.output.write_text(original+'\n'+extra)
print('Private preview built. No deployment.')
