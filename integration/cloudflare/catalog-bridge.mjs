// Read-only bridge. Never writes to D1, uses no API secrets.
const ESTR_CODES = ['imdb','tmdb','rt','mc'];
const ESTR_FEED = 'https://raw.githubusercontent.com/perappsia-droid/Estrenes/main/data/estrenos.json';
const ESTR_WEEK = /^\d{4}-\d{2}-\d{2} a \d{4}-\d{2}-\d{2}$/;
const ESTR_PLATFORMS = new Set(['Netflix','Movistar Plus+','Disney+','Prime Video']);
const estrDate = x => typeof x === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(x) && Number.isFinite(Date.parse(x)) && new Date(x+'T00:00:00Z').toISOString().slice(0,10)===x ? x : null;
const estrKey = (type,p,t) => [type,p,t].map(v=>String(v).normalize('NFC').trim().toLowerCase()).join('::');
const estrId = v => /^[1-9]\d*$/.test(String(v??'')) ? String(v) : null;
const estrNumber = (x,k) => typeof x==='number' && Number.isFinite(x) && x>=0 && x<=(['rt','mc'].includes(k)?100:10) ? x : null;
function validateEstrFeed(feed){
  if(!feed || !ESTR_WEEK.test(feed.semana||'') || !Array.isArray(feed.series)||!Array.isArray(feed.cine))throw Error('Invalid Estrenes feed');
  if(feed.historico!==undefined&&!Array.isArray(feed.historico))throw Error('Invalid historical feed');
  const weeks=[...(feed.historico||[]),feed];
  if(weeks.some(w=>!ESTR_WEEK.test(w.semana||'')||!Array.isArray(w.series)||!Array.isArray(w.cine)))throw Error('Invalid week');
  if(weeks.reduce((n,w)=>n+w.series.length+w.cine.length,0)>30000)throw Error('Oversized catalogue');
  return weeks;
}
function estrSnapshot(row){
  const byDay=new Map();
  for(const k of ['imdb','tmdb']){
    const value=estrNumber(row.notas?.[k],k);
    const date=estrDate(row.ratings_dates?.[k==='tmdb'?'tmdb':'omdb']??row.ratings_date);
    if(value===null||!date)continue;
    const day=byDay.get(date)||{date,fuentes:{}};
    day[k]=value;
    if(k==='imdb'&&/^tt\d+$/.test(row.imdb_id||''))day.fuentes[k]='https://www.imdb.com/title/'+row.imdb_id+'/';
    if(k==='tmdb'&&estrId(row.tmdb_id))day.fuentes[k]='https://www.themoviedb.org/'+(row.temporada?'tv':'movie')+'/'+row.tmdb_id;
    byDay.set(date,day);
  }
  return [...byDay.values()];
}
function estrHistory(existing, additions){
  const byDate=new Map((Array.isArray(existing)?existing:[]).filter(s=>s&&typeof s.date==='string').map(s=>[s.date,{...s,fuentes:{...s.fuentes}}]));
  for(const newDay of additions){
    const original=byDate.get(newDay.date);
    if(!original){byDate.set(newDay.date,newDay);continue;}
    // Existing values win even when explicitly blank; fill only absent keys.
    for(const k of ['imdb','tmdb'])if(!Object.hasOwn(original,k)&&Object.hasOwn(newDay,k)){
      original[k]=newDay[k];
      if(newDay.fuentes[k]&&!Object.hasOwn(original.fuentes,k))original.fuentes[k]=newDay.fuentes[k];
    }
  }
  return [...byDate.values()].sort((a,b)=>a.date.localeCompare(b.date));
}
function mergeEstrenesFeed(ranking, feed){
  const weeks=validateEstrFeed(feed);
  // Keep the entire native Ranking catalogue and all original IDs and fields.
  const result=ranking.map(row=>({...row}));
  const index=new Map(), idIndex=new Set(result.map(row=>row.id));
  for(let i=0;i<result.length;i++){
    const r=result[i],key=estrKey(r.tipo,r.plataforma,r.titulo);
    const matches=index.get(key)||[];matches.push(i);index.set(key,matches);
  }
  const seen=new Map();
  const report={added:0,matched:0,ambiguous:0,invalid:0};
  for(const week of weeks){
    for(const [family,type] of [['series','Serie'],['cine','Película']]){
      for(const row of week[family]){
        if(!row||typeof row.titulo!=='string'||!row.titulo.trim()||row.titulo.length>250||!ESTR_PLATFORMS.has(row.plataforma)){report.invalid++;continue;}
        const title=row.titulo.trim();
        const key=estrKey(type,row.plataforma,title);
        const season=type==='Serie'&&Number.isInteger(row.temporada)&&row.temporada>0?row.temporada:null;
        const identity=[type,row.plataforma,estrId(row.tmdb_id)||key,season||''].join('|');
        const prior=seen.get(key);
        if(prior&&prior!==identity){report.ambiguous++;continue;}
        seen.set(key,identity);
        const matches=index.get(key)||[];
        if(matches.length>1){report.ambiguous++;continue;}
        const metas={tmdbId:estrId(row.tmdb_id),imdbId:/^tt\d+$/.test(row.imdb_id||'')?row.imdb_id:null,season,week:week.semana,
          fecha:estrDate(row.fecha)||estrDate(row.alta_catalogo),ratings:Object.fromEntries(ESTR_CODES.map(k=>[k,estrNumber(row.notas?.[k],k)])),
          source:ESTR_FEED};
        if(matches.length===1){
          const n=matches[0],r=result[n];
          if(r.estrenes?.tmdbId&&metas.tmdbId&&r.estrenes.tmdbId!==metas.tmdbId){report.ambiguous++;continue;}
          result[n]={...r,estrenes:metas,history:estrHistory(r.history,estrSnapshot(row))};
          report.matched++;
        }else{
          if(idIndex.has(key)){report.ambiguous++;continue;}
          result.push({id:key,tipo:type,plataforma:row.plataforma,titulo:title,fecha:metas.fecha,genero:'',sinopsis:'',
            source:ESTR_FEED,verified:false,sample:false,history:estrSnapshot(row),estrenes:metas});
          index.set(key,[result.length-1]);idIndex.add(key);report.added++;
        }
      }
    }
  }
  return {titles:result,report};
}
export { validateEstrFeed, mergeEstrenesFeed, ESTR_FEED };
