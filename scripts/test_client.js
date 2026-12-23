const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('index.html', 'utf8');
const code = html.slice(html.indexOf("    const ORIGINAL_WEEK"), html.indexOf("    let catalogueWeek"))
  + html.slice(html.indexOf("    function readScores"), html.indexOf("    function scoreColorClass"));
const sandbox = {TextEncoder, PLATFORMS: ['Netflix','Movistar Plus+','Disney+','Prime Video']};
vm.createContext(sandbox);
vm.runInContext(code + '\nthis.merge = mergeCatalogue; this.average = computeAverage;', sandbox);
const week = '2026-12-21 a 2026-12-27';
const original = {id:'auto-old', week, period:'semana', type:'cine', platform:'Netflix', title:'Title', tag:'', imdb:9, rt:null, mc:null, note:'Personal'};
const film = {titulo:'Title', plataforma:'Netflix', tmdb_id:10, notas:{tmdb:7,imdb:6,rt:80,mc:60}};
const payload = {semana:week, series:[], cine:[film,{...film,tmdb_id:11}]};
const merged = sandbox.merge([original],payload).data;
assert.equal(merged.length,2);
assert.equal(merged[0].id,'auto-old');
assert.equal(merged[0].note,'Personal');
assert.equal(merged[0].tmdbId,'10');
assert.equal(merged[0].imdb,9);
assert.equal(sandbox.average(merged[0]),7.5);
const renamed = sandbox.merge(merged,{...payload,cine:[{...film,titulo:'New title'},payload.cine[1]]}).data;
assert.equal(renamed.length,2);
assert.equal(renamed[0].note,'Personal');
assert.equal(renamed[0].id,'auto-old');
const removed = sandbox.merge(renamed,{...payload,cine:[]}).data;
assert.equal(removed.length,1);
assert.equal(removed[0].note,'Personal');
console.log('Client: identity, duplicates, personal notes, averages and legacy migration verified');

const statusLabel = {textContent:''};
const calls = [];
Object.assign(sandbox, {
  URL, AbortSignal,
  window:{location:{href:'https://perappsia-droid.github.io/Estrenes/'}},
  document:{getElementById:()=>statusLabel},
  state:{data:[original]},
  saveData:()=>{}, render:()=>{},
  fetch:async url=>{
    calls.push(url);
    return {ok:calls.length===2, json:async()=>payload};
  }
});
vm.runInContext('let catalogueWeek = "";\n' +
  html.slice(html.indexOf("    async function refreshCatalogue"), html.indexOf("    function readScores")) +
  '\nthis.refresh=refreshCatalogue;', sandbox);
(async ()=>{
  await sandbox.refresh();
  assert.equal(calls.length,2);
  assert.ok(calls[0].startsWith('https://perappsia-droid.github.io/Estrenes/data/estrenos.json?v='));
  assert.ok(calls[1].startsWith('https://raw.githubusercontent.com/perappsia-droid/Estrenes/main/data/estrenos.json?v='));
  assert.equal(sandbox.state.data.length,2);
  assert.equal(sandbox.state.data[0].note,'Personal');
  assert.match(statusLabel.textContent,/Catálogo:/);
  console.log('Client: deployed catalogue preferred, raw fallback and personal notes verified');
})().catch(error=>{console.error(error);process.exitCode=1;});

vm.runInContext(html.slice(html.indexOf("    const CHILD_IDS"), html.indexOf("    function renderPlatformGroup")) + '\nthis.filter = filterItems;',sandbox);
Object.assign(sandbox.state,{platform:'Todas', onlyRated:false, search:'', showExcluded:false});
const examples = [
  {type:'cine',title:'Yakari',tmdbId:'670497',platform:'Movistar Plus+',note:'Personal'},
  {type:'cine',title:'Kung Fu Panda',tmdbId:'9502',platform:'Netflix'},
  {type:'serie',title:'Pocoyó T2',platform:'Netflix'},
  {type:'serie',title:'Futurama T12',platform:'Disney+'}
];
assert.equal(sandbox.filter(examples).length,2);
assert.equal(examples[0].note,'Personal');
sandbox.state.showExcluded = true;
assert.equal(sandbox.filter(examples).length,4);
console.log('Client: child-targeted titles hidden reversibly; animation retained');
