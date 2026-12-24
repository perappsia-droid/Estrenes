import assert from 'node:assert/strict';
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import path from 'node:path';
const [originalFile,previewFile,dbFile,feedFile]=process.argv.slice(2);
const original=(await import(pathToFileURL(path.resolve(originalFile)))).default;
const preview=(await import(pathToFileURL(path.resolve(previewFile)))).default;
const data=JSON.parse(fs.readFileSync(dbFile,'utf8'));
const feed=JSON.parse(fs.readFileSync(feedFile,'utf8'));
const before=JSON.stringify(data);
const DB={
 prepare(sql){return {
  async all(){if(sql.includes('FROM catalog'))return{results:data.catalog};if(sql.includes('FROM preferences'))return{results:data.preferences};throw Error('Unexpected query');},
  async first(){return data.sync_receipts.filter(r=>r.count!==null).sort((a,b)=>b.stamp-a.stamp)[0]??null;}
 }},
 async batch(items){return items.map(()=>({success:true}));}
};
const env={DB,CARTELERA_PASSWORD:'test-only-not-real-secret'};
let connected=false;
globalThis.fetch=async (url)=>{
 if(String(url).includes('/Estrenes/main/data/estrenos.json')&&connected)return new Response(JSON.stringify(feed));
 return new Response('Not available',{status:503});
};
const request=(worker,route,options={})=>worker.fetch(new Request('https://preview.invalid'+route,options),env);
const base=await (await request(original,'/api/catalog')).json();
assert.ok(base.titles.length>0);
const offline=await (await request(preview,'/api/catalog')).json();
assert.equal(offline.estrenesStatus,'unavailable');
assert.deepEqual(offline.titles,base.titles);
connected=true;
const combined=await (await request(preview,'/api/catalog')).json();
assert.equal(combined.estrenesStatus,'connected');
assert.ok(combined.titles.length>base.titles.length);
for(const old of base.titles){
 const updated=combined.titles.find(t=>t.id===old.id);
 assert.ok(updated,'lost ranking id');
 for(const [k,v] of Object.entries(old))if(k!=='history')assert.deepEqual(updated[k],v);
 for(const day of old.history??[]){
  const same=updated.history.find(x=>x.date===day.date);
  assert.ok(same);
  for(const [key,value] of Object.entries(day))if(key!=='fuentes')assert.deepEqual(same[key],value);
 }
}
assert.equal((await request(preview,'/api/admin/catalog')).status,401);
assert.equal((await request(preview,'/api/preferences',{method:'POST',body:'{}'})).status,401);
assert.equal((await request(preview,'/estrenes/')).status,200);
assert.deepEqual(await (await request(preview,'/estrenes/data/estrenos.json')).json(),feed);
assert.equal((await request(preview,'/ranking.webmanifest')).status,200);
const home=await (await request(preview,'/')).text();
assert.ok(home.includes('/estrenes/'));
assert.equal(JSON.stringify(data),before);
console.log('Preview: offline fallback, original IDs and scores, protected endpoints, weekly page, PWA and D1 unchanged.', {original:base.titles.length,combined:combined.titles.length,report:combined.estrenesReport});
