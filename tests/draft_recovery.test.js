const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('fs').readFileSync('static/tools/assignments.js', 'utf8');
const saveCode = source.slice(source.indexOf('  const savedDrafts ='), source.indexOf('  async function createFreshDraft'));
function setup(status = 404, consent = true, files = []) {
  const calls = [];
  const draft = {topicInput:'Induction motors', pdfStyle:'original', academicYear:'2026-2027'};
  const ctx = {
    renderOp:null, URL, window:{location:{href:'https://example.org/?draft=old'}},
    currentBundle:{id:'old', reportType:'seminar', draft:{...draft}, files},
    clearTimeout(){}, saveTimer:null, setSavePill(){}, invalidatePreview(){}, renderPhotosList(){},
    confirm:()=>consent, ACTIVE_DRAFT_KEY:'id',
    setGlobalAlert:msg=>ctx.alert=msg,
    sessionStorage:{setItem:(k,v)=>ctx.saved=v},
    history:{replaceState:(s,t,url)=>ctx.url=url.href},
    async fetch(path, req) {
      calls.push([path,req.method]);
      const code = path.endsWith('/old') ? status : 200;
      const data = code !== 200 ? {detail:'Draft not found.'} :
        {id:'new',files:[],draft:JSON.parse(req.body).draft || {}};
      return {status:code,ok:code===200,json:async()=>data};
    }
  };
  vm.runInNewContext(saveCode,ctx);
  return {ctx,calls,draft};
}
test('Generate after a stale autosave restores the visible draft and selected style once',async()=>{
  const {ctx,calls,draft}=setup();
  const first=ctx.saveNow();
  const next=ctx.saveNow(true);
  assert.equal(await first,false);
  assert.equal(await next,true);
  assert.equal(ctx.saved,'new');
  assert.match(ctx.url,/draft=new/);
  assert.deepEqual(ctx.currentBundle.draft,draft);
  assert.deepEqual(calls.map(c=>c[1]),['PUT','PUT','POST','PUT']);
  assert.ok(calls.at(-1)[0].endsWith('/new'));
});
test('no silent copy on autosave, declined recovery or permission/server errors',async()=>{
  for(const [status,consent,generate] of [[404,true,false],[404,false,true],[403,true,true],[500,true,true]]){
    const {ctx,calls}=setup(status,consent);
    assert.equal(await ctx.saveNow(generate),false);
    assert.equal(calls.length,1);
  }
});
test('lost files stop generation after saving recovered fields',async()=>{
  const {ctx,draft}=setup(404,true,[{id:1}]);
  assert.equal(await ctx.saveNow(true),false);
  assert.deepEqual(ctx.currentBundle.draft,draft);
  assert.match(ctx.alert,/upload/);
});
