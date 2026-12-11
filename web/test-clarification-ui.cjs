"use strict";
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
const tools=process.env.JINGBAN_UI_TEST_TOOLS||path.resolve(root,'../ui_test_tools');
const {JSDOM}=require(require.resolve('jsdom',{paths:[tools]}));
const {getOptions}=require('./clarification-options.js');
const sid='11111111-1111-4111-8111-111111111111';
const result=(field,status='clarify')=>({status,clarification_field:field,answer:status==='clarify'?'请补充当前条件。':'资料回答。',session_id:sid,sources:[]});
const reply=(body,status=200)=>({ok:status>=200&&status<300,status,json:async()=>body});
async function until(check){for(let i=0;i<100;i++){if(check())return;await new Promise(r=>setTimeout(r,5));}throw Error('UI did not settle');}
function setup(t,{turns=null,post=async()=>result('channel'),historyStatus=200,pending=false,health={data_mode:'draft'}}={}){
 const dom=new JSDOM(fs.readFileSync(path.join(__dirname,'index.html'),'utf8'),{url:'http://127.0.0.1:18091/chat',runScripts:'outside-only',pretendToBeVisual:true});
 t.after(()=>dom.window.close());
 const w=dom.window,posts=[];
 if(turns!==null)w.sessionStorage.setItem('beijing-guide.session',sid);
 if(pending)w.sessionStorage.setItem('beijing-guide.pending-request',JSON.stringify({request_id:'22222222-2222-4222-8222-222222222222',session_id:sid}));
 w.fetch=async(url,options={})=>{
  if(url==='/health')return reply(health);
  if(url==='/api/chat'){const body=JSON.parse(options.body);posts.push(body);return reply(await post(body));}
  if(url.startsWith('/api/requests/'))return reply({status:'not_saved'},202);
  if(url.startsWith('/api/sessions/'))return reply({turns:(turns||[]).map(response=>({message:'历史问题',response}))},historyStatus);
  throw Error('Unexpected request '+url);
 };
 for(const file of ['answer-groups.js','clarification-options.js','chat.js'])w.eval(fs.readFileSync(path.join(__dirname,file),'utf8'));
 const doc=w.document;
 return {w,doc,posts,buttons:()=>[...doc.querySelectorAll('[data-clarification-choice]')],area:()=>doc.getElementById('clarification-choices'),input:()=>doc.getElementById('question'),send(message){const input=doc.getElementById('question');input.value=message;input.dispatchEvent(new w.Event('input',{bubbles:true}));doc.getElementById('chat-form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));}};
}

test('only supported, well-formed current clarifications offer choices',()=>{
 for(const r of [null,result('channel','answer'),result('unknown'),result('__proto__'),{status:'clarify',clarification_field:['channel']}])assert.deepEqual(getOptions(r),[]);
 assert.equal(getOptions(result('channel')).length,2);
 assert.equal(getOptions(result('initial_path')).length,4);
 const one=getOptions(result('channel'));one[0].message='changed';assert.equal(getOptions(result('channel'))[0].message,'我准备线上办理');
});

test('click fills reviewable text and never sends or persists a personal answer',async t=>{
 const ui=setup(t,{turns:[result('channel')]});
 await until(()=>!ui.input().disabled);
 assert.equal(ui.area().hidden,false);
 ui.buttons()[0].click();
 assert.equal(ui.input().value,'我准备线上办理');
 assert.equal(ui.posts.length,0);
 assert.equal(ui.doc.activeElement,ui.input());
 assert.equal(ui.doc.getElementById('counter').textContent,'7 / 1500');
 assert.equal(ui.doc.getElementById('send').disabled,false);
 const keys=[...Array(ui.w.sessionStorage.length)].map((_,i)=>ui.w.sessionStorage.key(i));
 assert.deepEqual(keys,['beijing-guide.session']);
});

test('restored history offers only the last unanswered field',async t=>{
 const ui=setup(t,{turns:[result('hukou'),result('channel')]});
 await until(()=>!ui.input().disabled);
 assert.deepEqual(ui.buttons().map(b=>b.textContent),['线上办理','窗口办理']);
 assert.equal(ui.posts.length,0);
});

test('restored completed answer and unknown field leave no old options',async t=>{
 for(const last of [result(null,'answer'),result('unknown')]){
  const ui=setup(t,{turns:[result('hukou'),last]});await until(()=>!ui.input().disabled);
  assert.equal(ui.buttons().length,0);assert.equal(ui.area().hidden,true);
 }
});

test('sending clears old choices; only a new server clarification recreates them',async t=>{
 let complete;
 const ui=setup(t,{turns:[result('channel')],post:()=>new Promise(r=>{complete=r;})});
 await until(()=>!ui.input().disabled);
 const old=ui.buttons()[0];old.click();ui.send(ui.input().value);
 assert.equal(ui.posts.length,1);assert.equal(ui.area().hidden,true);assert.equal(ui.buttons().length,0);
 assert.equal(ui.input().disabled,true);
 old.dispatchEvent(new ui.w.Event('click'));assert.equal(ui.input().value,'');
 complete(result('hukou'));await until(()=>!ui.input().disabled);
 assert.deepEqual(ui.buttons().map(b=>b.textContent),['北京户籍','外省市户籍']);
 assert.equal(ui.posts[0].message,'我准备线上办理');
});

test('network failure and unresolved request never reactivate old choices',async t=>{
 const ui=setup(t,{turns:[result('channel')],post:()=>{throw new TypeError('network');}});
 await until(()=>!ui.input().disabled);ui.send('线上办理');
 await until(()=>ui.doc.querySelector('.retry'));
 assert.equal(ui.area().hidden,true);assert.equal(ui.buttons().length,0);assert.equal(ui.input().disabled,true);
 assert.ok(ui.w.sessionStorage.getItem('beijing-guide.pending-request'));
 ui.doc.getElementById('new-chat').click();
 assert.equal(ui.input().disabled,false);assert.equal(ui.area().hidden,true);assert.equal(ui.posts.length,1);
});

test('new chat clears choices and the previous session without submitting',async t=>{
 const ui=setup(t,{turns:[result('age_under16')]});await until(()=>!ui.input().disabled);
 ui.buttons()[0].click();assert.equal(ui.input().value,'申请人未满16周岁');
 ui.doc.getElementById('new-chat').click();
 assert.equal(ui.input().value,'');assert.equal(ui.buttons().length,0);assert.equal(ui.area().hidden,true);
 assert.equal(ui.w.sessionStorage.getItem('beijing-guide.session'),null);assert.equal(ui.posts.length,0);
});

test('failed restore and pending recovery block choices until state is known',async t=>{
 const failed=setup(t,{turns:[result('channel')],historyStatus:503});
 await until(()=>failed.doc.getElementById('session-note').textContent.includes('历史记录暂未加载'));
 assert.equal(failed.area().hidden,true);assert.equal(failed.input().disabled,true);assert.equal(failed.posts.length,0);
 const pending=setup(t,{pending:true});
 await until(()=>pending.doc.getElementById('recovery-note').textContent.includes('还没有已保存的回答'));
 assert.equal(pending.area().hidden,true);assert.equal(pending.input().disabled,true);assert.equal(pending.posts.length,0);
});

test('field reference runtime is identified in the connection label',async t=>{const ui=setup(t,{health:{data_mode:'draft',retrieval_mode:'direct_fields'}});await until(()=>ui.doc.getElementById('health-label').textContent.includes('字段参考模式'));assert.equal(ui.posts.length,0);});
